#자이거는 백엔드 기능들이 지금까지 의도한 대로 작동하는지 자동으로 검사하는 파일.
"""브라우저와 만나는 API 계약을 테스트 DB와 모의 GMS 응답으로 검증합니다."""

import base64
import json
import tempfile
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from django.conf import settings
from django.core.management import call_command
from django.test import Client, SimpleTestCase, TestCase, override_settings

from .models import Book, Gift, Illustration, Message, ReadingLog, Wishlist

# 테스트 환경 준비
#     ↓
# 가상의 사용자 요청 실행
#     ↓
# 실제 반환값과 예상 반환값 비교
#     ↓
# 일치하면 PASS
# 불일치하면 FAIL
#     ↓
# 테스트용 데이터 정리

class FlowTestCase(TestCase):
    """DRF 요청에 필요한 CSRF, 추천 도서, 테스트용 파일 경로를 준비하는 공통 클래스."""

    @classmethod
    def setUpTestData(cls):
        """테스트 클래스에서 사용할 도서와 문장을 한 번 적재합니다."""
        call_command("seed_catalog")

    def setUp(self):
        """각 테스트에 새 브라우저 세션과 임시 이미지 폴더를 마련합니다."""
        self.client = Client(enforce_csrf_checks=True)
        self.temp_media = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_media.cleanup)
        self.enterContext(override_settings(MEDIA_ROOT=self.temp_media.name))
        self.bootstrap(self.client)

    def bootstrap(self, client):
        """세션 API에서 토큰을 받아 이후 쓰기 요청의 헤더에 넣습니다."""
        response = client.get("/api/session/")
        self.assertEqual(response.status_code, 200)
        client.defaults["HTTP_X_CSRFTOKEN"] = response.json()["csrf"]

    def create_log(self, request_id=None, **fields):
        """기본 독서록을 제출합니다. 필드 인자로 경계 조건을 재현할 수 있습니다."""
        return self.client.post(
            "/api/logs/",
            {"request_id": str(request_id or uuid4()), "book_title": "눈의 여왕",
             "book_author": "안데르센", "content": "등불을 들고 다리를 건너는 장면이 기억에 남았다.",
             **fields},
            content_type="application/json",
        )

    def open_gift(self, url, x=0.83, y=0.5):
        """기본값으로 샘플 그림 속 산타의 정규화 위치를 보냅니다."""
        return self.client.post(url + "gift/", {"x": x, "y": y}, content_type="application/json")


@override_settings(SANTA_MODE="demo")
class StoryFlowTests(FlowTestCase):
    """샘플 삽화로 독서록·선물·책장과 세션 경계를 함께 검증합니다."""

    def test_demo_flow_is_idempotent_and_scoped_to_a_guest(self):
        """중복 요청의 결과가 같고, 다른 세션에서 내 독서록을 읽거나 수정할 수 없는지 확인합니다."""
        request_id = uuid4()
        first = self.create_log(request_id)
        self.assertEqual(first.status_code, 201)
        entry = first.json()
        url = f'/api/logs/{entry["id"]}/'
        self.assertEqual(self.create_log(request_id).status_code, 200)
        self.assertEqual(ReadingLog.objects.count(), 1)
        self.assertEqual(self.open_gift(url).status_code, 409)

        drawing = self.client.post(url + "illustration/", {}, content_type="application/json")
        self.assertEqual(drawing.status_code, 200)
        self.assertEqual(drawing.json()["illustration"]["status"], "done")
        with patch("santa.views.generate_demo") as generator:
            self.assertEqual(self.client.post(url + "illustration/", {}, content_type="application/json").status_code, 200)
            generator.assert_not_called()
        self.assertEqual(self.client.get(url + "image/").status_code, 200)
        self.assertEqual(self.open_gift(url, x=0.23, y=0.5).status_code, 409)

        gift = self.open_gift(url).json()
        self.assertEqual(self.open_gift(url).json(), gift)
        self.assertEqual(Gift.objects.count(), 1)
        wish_url = f'/api/wishlist/{gift["book"]["id"]}/'
        for _ in range(2):
            self.assertEqual(self.client.put(wish_url).status_code, 200)
        self.assertEqual(Wishlist.objects.count(), 1)
        self.assertEqual(self.client.get("/api/wishlist/").json(), [gift["book"]])

        other = Client(enforce_csrf_checks=True)
        self.bootstrap(other)
        self.assertEqual(other.get("/api/logs/").json(), [])
        self.assertEqual(other.get(url).status_code, 404)
        self.assertEqual(other.get(url + "image/").status_code, 404)
        self.assertEqual(other.post(url + "gift/", {}, content_type="application/json").status_code, 404)
        self.assertEqual(other.delete(wish_url).status_code, 204)
        self.assertEqual(Wishlist.objects.count(), 1)

    def test_account_has_separate_shelf_and_logout_restores_guest_shelf(self):
        """로그인 전후 소유자가 바뀌어도 각자의 기록이 독립적으로 남는지 확인합니다."""
        self.create_log()
        response = self.client.post(
            "/api/session/", {"action": "register", "username": "reader", "password": "winter-river-2944"},
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["username"], "reader")
        self.client.defaults["HTTP_X_CSRFTOKEN"] = response.json()["csrf"]
        self.assertEqual(self.client.get("/api/logs/").json(), [])
        self.assertEqual(self.create_log().status_code, 201)
        self.assertEqual(self.client.delete("/api/session/").status_code, 200)
        records = self.client.get("/api/logs/").json()
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["id"], ReadingLog.objects.order_by("pk").first().pk)

    def test_csrf_is_required_for_guest_writes(self):
        """게스트의 쓰기 요청에도 CSRF 검사가 실행되는지 확인합니다."""
        response = self.client.post("/api/logs/", {}, content_type="application/json", HTTP_X_CSRFTOKEN="")
        self.assertEqual(response.status_code, 403)

    def test_seed_keeps_the_catalog_counts(self):
        """시드 명령을 반복해도 같은 추천 도서와 문장이 중복되지 않는지 확인합니다."""
        call_command("seed_catalog")
        self.assertEqual(Book.objects.count(), 100)
        self.assertEqual(Message.objects.count(), 80)

    def test_reaction_accepts_three_choices_and_old_clients_can_omit_it(self):
        """평가 세 값이 왕복하고, 필드를 보내지 않는 옛 요청도 저장되는지 확인합니다."""
        self.assertEqual(self.create_log().json()["reaction"], "")
        for reaction in ["", "liked", "disliked"]:
            with self.subTest(reaction=reaction):
                entry = self.create_log(reaction=reaction).json()
                self.assertEqual(self.client.get(f'/api/logs/{entry["id"]}/').json()["reaction"], reaction)
        self.assertEqual(self.create_log(reaction="unknown").status_code, 400)

    def test_redraw_replaces_current_gift_and_keeps_saved_books(self):
        """추천을 바꿔도 선반은 남고, 같은 선물 버전으로 보낸 중복 요청은 한 번만 처리됩니다."""
        entry = self.create_log().json()
        url = f'/api/logs/{entry["id"]}/'
        redraw_url = url + "gift/redraw/"
        self.assertEqual(self.client.post(redraw_url, {"revision": 1}, content_type="application/json").status_code, 409)
        self.client.post(url + "illustration/", {}, content_type="application/json")

        first = self.open_gift(url).json()
        wish_url = f'/api/wishlist/{first["book"]["id"]}/'
        self.assertEqual(self.client.put(wish_url).status_code, 200)
        payload = {"revision": first["revision"]}
        second = self.client.post(redraw_url, payload, content_type="application/json").json()
        self.assertNotEqual(first["book"]["id"], second["book"]["id"])
        self.assertEqual(second["revision"], first["revision"] + 1)
        self.assertEqual(self.client.post(redraw_url, payload, content_type="application/json").json(), second)
        self.assertEqual(self.open_gift(url).json(), second)
        self.assertEqual(Gift.objects.count(), 1)
        self.assertEqual(self.client.get("/api/wishlist/").json(), [first["book"]])
        self.assertEqual(self.client.put(wish_url).status_code, 200)

        other = Client(enforce_csrf_checks=True)
        self.bootstrap(other)
        self.assertEqual(other.post(redraw_url, payload, content_type="application/json").status_code, 404)

    def test_demo_regeneration_replaces_image_and_rejects_stale_click(self):
        """새 그림과 마스크가 함께 바뀌며, 이전 그림에서 보낸 클릭은 거절되는지 확인합니다."""
        entry = self.create_log().json()
        url = f'/api/logs/{entry["id"]}/'
        generate_url = url + "illustration/"
        first = self.client.post(generate_url, {}, content_type="application/json").json()["illustration"]
        payload = {"regenerate": True, "revision": first["revision"]}
        second = self.client.post(generate_url, payload, content_type="application/json").json()["illustration"]
        self.assertNotEqual(first["image"], second["image"])
        self.assertNotEqual(first["santa_polygon"], second["santa_polygon"])
        self.assertEqual(self.client.post(generate_url, payload, content_type="application/json").json()["illustration"], second)
        stale_hit = {"x": 0.83, "y": 0.5, "revision": first["revision"]}
        self.assertEqual(self.client.post(url + "gift/", stale_hit, content_type="application/json").status_code, 409)
        self.assertEqual(len(list((Path(settings.MEDIA_ROOT) / "illustrations").iterdir())), 1)


def sample_png():
    """샘플 이미지를 실제 GMS와 같은 PNG 바이트 형식으로 변환합니다."""
    from io import BytesIO
    from PIL import Image

    with Image.open(settings.SHARED_DIR / "public" / "art" / "sample.webp") as source:
        stream = BytesIO()
        source.save(stream, format="PNG")
        return stream.getvalue()


@override_settings(SANTA_MODE="live")
class LivePipelineTests(FlowTestCase):
    """유료 호출 없이 GMS 실패 처리, 삽화 버전 변경과 YOLO‑E 결과 연결을 검증합니다."""

    def test_detection_failure_keeps_the_image_and_reading_log(self):
        """산타를 못 찾아도 이미지 파일과 독서록이 표시되는지 확인합니다."""
        entry = self.create_log().json()
        url = f'/api/logs/{entry["id"]}/'
        with patch.dict("os.environ", {"GMS_API_KEY": "test-key"}), patch(
            "santa.image_generation.generate_illustration", return_value=sample_png(),
        ) as generator, patch("santa.views.detect_santa", return_value=[]) as detector:
            response = self.client.post(url + "illustration/", {}, content_type="application/json")
        self.assertEqual(response.status_code, 200)
        self.assertIn("눈의 여왕", generator.call_args.args[0])
        self.assertIn("early-Renaissance", generator.call_args.args[0])
        self.assertEqual(detector.call_args.args[0].mode, "RGB")
        item = response.json()["illustration"]
        self.assertEqual(item["status"], "done")
        self.assertEqual(item["issue"], "santa_missed")
        self.assertIsNone(item["santa_polygon"])
        self.assertEqual(self.client.get(url + "image/").status_code, 200)
        self.assertEqual(self.open_gift(url).status_code, 409)

    def test_missing_key_leaves_the_reading_log_ready_for_generation(self):
        """GMS 키가 없을 때 작업을 점유하지 않아 설정 후 다시 요청할 수 있는지 확인합니다."""
        entry = self.create_log().json()
        url = f'/api/logs/{entry["id"]}/'
        with patch.dict("os.environ", {"GMS_API_KEY": ""}):
            response = self.client.post(url + "illustration/", {}, content_type="application/json")
        self.assertEqual(response.status_code, 503)
        illustration = self.client.get(url).json()["illustration"]
        self.assertEqual(illustration["status"], "pending")
        self.assertFalse(illustration["started"])

    def test_authentication_and_permission_errors_have_distinct_issues(self):
        """401과 403을 구분된 상태 코드로 화면에 전달하는지 확인합니다."""
        import httpx
        from openai import AuthenticationError, PermissionDeniedError

        for status, error_type, issue in [
            (401, AuthenticationError, "image_authentication"),
            (403, PermissionDeniedError, "image_permission"),
        ]:
            with self.subTest(status=status):
                entry = self.create_log().json()
                url = f'/api/logs/{entry["id"]}/illustration/'
                upstream = httpx.Response(status, request=httpx.Request("POST", "https://gms.ssafy.io/gmsapi/api.openai.com/v1/images/generations"))
                error = error_type("Image access denied", response=upstream, body=None)
                with patch.dict("os.environ", {"GMS_API_KEY": "test-key"}), patch(
                    "santa.image_generation.generate_illustration", side_effect=error,
                ), self.assertLogs("santa.views", level="WARNING") as logs:
                    result = self.client.post(url, {}, content_type="application/json").json()["illustration"]
                self.assertEqual(result["status"], "failed")
                self.assertEqual(result["issue"], issue)
                self.assertTrue(result["can_retry"])
                self.assertIn(f"HTTP {status}", logs.output[0])

    def test_legacy_access_failure_can_retry_the_same_log_once_at_a_time(self):
        """이전 버전에서 권한 오류가 저장된 독서록도 같은 ID에서 다시 그릴 수 있는지 확인합니다."""
        entry = self.create_log().json()
        url = f'/api/logs/{entry["id"]}/illustration/'
        Illustration.objects.filter(reading_log_id=entry["id"]).update(status="failed", issue="image_access")

        def generate_image(_prompt):
            """작업이 진행되는 동안 같은 요청이 한 번 더 들어오는 상황을 만듭니다."""
            duplicate = self.client.post(url, {"retry": True}, content_type="application/json")
            self.assertEqual(duplicate.status_code, 202)
            return sample_png()

        with patch.dict("os.environ", {"GMS_API_KEY": "test-key"}), patch(
            "santa.image_generation.generate_illustration", side_effect=generate_image,
        ) as generator, patch("santa.views.detect_santa", return_value=[]):
            stored_failure = self.client.post(url, {}, content_type="application/json").json()["illustration"]
            self.assertEqual(stored_failure["issue"], "image_access")
            self.assertTrue(stored_failure["can_retry"])
            generator.assert_not_called()

            retried = self.client.post(url, {"retry": True}, content_type="application/json").json()
            self.assertEqual(retried["id"], entry["id"])
            self.assertEqual(retried["illustration"]["status"], "done")
            self.assertFalse(retried["illustration"]["can_retry"])
            self.client.post(url, {"retry": True}, content_type="application/json")
            generator.assert_called_once()
        self.assertEqual(ReadingLog.objects.count(), 1)

    def test_failed_regeneration_keeps_previous_image_mask_and_gift(self):
        """재생성에 실패해도 기존 그림, 클릭 영역, 이미 받은 선물을 사용할 수 있는지 확인합니다."""
        import httpx
        from openai import APIConnectionError

        entry = self.create_log().json()
        url = f'/api/logs/{entry["id"]}/'
        generate_url = url + "illustration/"
        polygon = [[[0.7, 0.3], [0.9, 0.3], [0.9, 0.7], [0.7, 0.7]]]
        connection_error = APIConnectionError(
            request=httpx.Request("POST", "https://gms.ssafy.io/gmsapi/api.openai.com/v1/images/generations"),
        )
        with patch.dict("os.environ", {"GMS_API_KEY": "test-key"}), patch(
            "santa.image_generation.generate_illustration", side_effect=[sample_png(), connection_error],
        ), patch("santa.views.detect_santa", return_value=polygon):
            first = self.client.post(generate_url, {}, content_type="application/json").json()["illustration"]
            gift = self.open_gift(url).json()
            payload = {"regenerate": True, "revision": first["revision"]}
            with self.assertLogs("santa.views", level="WARNING"):
                result = self.client.post(generate_url, payload, content_type="application/json").json()
        self.assertEqual(result["gift"], gift)
        self.assertEqual(result["illustration"]["status"], "done")
        self.assertEqual(result["illustration"]["issue"], "image_connection")
        self.assertEqual(result["illustration"]["santa_polygon"], polygon)
        self.assertEqual(self.client.get(result["illustration"]["image"]).status_code, 200)


class ImageRequestTests(SimpleTestCase):
    """DB 없이 SDK가 만드는 HTTP 요청의 목적지, 인증, 응답 디코딩을 검증합니다."""

    def test_flare_request_uses_images_endpoint_and_decodes_base64(self):
        """실제 네트워크 호출 없이 GMS 주소와 PNG 생성 요청을 검사합니다."""
        import httpx
        from openai import OpenAI

        from .image_generation import generate_illustration

        image_bytes = b"image fixture"

        def images_api(request):
            """실제 요청 형식을 확인하고 base64가 든 모의 응답을 돌려줍니다."""
            self.assertEqual(str(request.url), "https://gms.ssafy.io/gmsapi/api.openai.com/v1/images/generations")
            self.assertEqual(request.headers["Authorization"], "Bearer test-key")
            body = json.loads(request.content)
            self.assertEqual(body["model"], "gpt-image-2.5-flare")
            self.assertEqual(body["size"], "1536x1024")
            self.assertEqual(body["output_format"], "png")
            self.assertEqual(body["prompt"], "겨울 동화 장면")
            return httpx.Response(200, json={
                "created": 1, "data": [{"b64_json": base64.b64encode(image_bytes).decode("ascii")}],
            })

        transport = httpx.MockTransport(images_api)
        environment = {"GMS_API_KEY": "test-key", "GMS_IMAGE_MODEL": "gpt-image-2.5-flare"}
        with patch.dict("os.environ", environment), patch(
            "santa.image_generation.OpenAI",
            side_effect=lambda **options: OpenAI(http_client=httpx.Client(transport=transport), **options),
        ):
            self.assertEqual(generate_illustration("겨울 동화 장면"), image_bytes)


class SantaSearchTests(SimpleTestCase):

    def test_multiple_santas_and_duplicate_removal(self):
        from .santa_segmentation import _merge_candidates, contains

        a = [[[0.1, 0.1], [0.3, 0.1], [0.3, 0.4], [0.1, 0.4]]]
        b = [[[0.6, 0.1], [0.8, 0.1], [0.8, 0.4], [0.6, 0.4]]]

        first = dict(
            is_santa=True, score=0.8, strong=True, view=0,
            box=[0.1, 0.1, 0.3, 0.4], polygons=a
        )

        second = dict(
            is_santa=True, score=0.7, strong=True, view=0,
            box=[0.6, 0.1, 0.8, 0.4], polygons=b
        )

        duplicate = {**first, "view": 1, "score": 0.6}

        result = _merge_candidates([first, second, duplicate])

        self.assertEqual(result, [a, b])
        self.assertTrue(contains(result, 0.2, 0.2))
        self.assertTrue(contains(result, 0.7, 0.2))
        self.assertFalse(contains(result, 0.45, 0.2))
        self.assertTrue(contains(a, 0.2, 0.2))

    def test_weak_detection_needs_second_view_and_negative_veto(self):
        from .santa_segmentation import _merge_candidates

        mask = [[[0.1, 0.1], [0.3, 0.1], [0.3, 0.4]]]

        candidate = dict(
            is_santa=True, score=0.25, strong=False, view=0,
            box=[0.1, 0.1, 0.3, 0.4], polygons=mask
        )

        corroborated = {**candidate, "view": 1}

        other = {
            **candidate,
            "is_santa": False,
            "score": 0.6,
            "view": 2
        }

        self.assertEqual(_merge_candidates([candidate]), [])
        self.assertEqual(
            _merge_candidates([candidate, corroborated]), [mask]
        )
        self.assertEqual(
            _merge_candidates([candidate, corroborated, other]), []
        )

    def test_always_checks_tiles(self):
        from PIL import Image
        from .santa_segmentation import detect_santa

        image = Image.new("RGB", (100, 80))

        with patch(
            "santa.santa_segmentation.load_santa_model"
        ) as load, patch(
            "santa.santa_segmentation._find_candidates",
            return_value=[]
        ) as find:

            load.return_value.predict.side_effect = [
                ["whole"],
                ["a", "b", "c", "d"]
            ]

            self.assertEqual(detect_santa(image), [])
            self.assertEqual(find.call_count, 5)
            self.assertEqual(
                find.call_args.args,
                ("d", (100, 80), (36, 29))
            )