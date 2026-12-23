"""독서록을 고정 화풍 프롬프트로 변환하고 SSAFY GMS에서 이미지 바이트를 받습니다."""

import base64
# 문자열 형태로 전달받은 이미지 데이터를
# 실제 이미지 바이트 데이터로 변환하기 위해 사용

import os
# 환경변수에 저장된 API 키와 모델 설정을 가져오기 위해 사용


from openai import OpenAI

# OpenAI SDK는 요청 형식을 만드는 데 쓰고, 실제 목적지는 SSAFY GMS 프록시로 지정합니다.
GMS_BASE_URL = "https://gms.ssafy.io/gmsapi/api.openai.com/v1"
DEFAULT_IMAGE_MODEL = "gpt-image-2.5-flare"

# 저작권에 민감한 도서의 독창적 삽화 생성 지침
COPYRIGHT_SAFE_PROMPT = """
If the reading note references copyrighted books or characters,
create an original visual interpretation.

Preserve the narrative, emotional atmosphere, and setting.
Reimagine characters with original facial features, hairstyles,
clothing, and accessories.

Do not reproduce recognizable character designs, official
illustrations, iconic costumes, logos, or movie scenes.

Use the book title and author only as narrative context.
Create an original fairy-tale illustration inspired by the reading note.

Maintain all specified painting style and Santa Claus requirements.
"""

def build_prompt(reading_log):
    """화풍·구도·산타의 외형은 고정하고 독서록에서 장면만 가져옵니다."""
    # f로 시작한 문자열의 중괄호에는 실제 독서록 필드가 들어갑니다. 여러 줄이라 삼중 따옴표를 씁니다.
    # 산타를 다른 인물과 겹치지 않게 지시하면 다음 단계에서 실루엣을 찾기 쉽습니다.
    return f"""Paint one full-bleed landscape fairy-tale illustration in a fixed late-medieval to early-Renaissance style.
Use the visual language of a 15th-century illuminated manuscript and a painted panel:
delicate drawn contours, layered egg-tempera brushwork, muted lapis and ochre, vermilion accents,
and soft warm light against deep indigo shadows. Render materials and scenery with period-painting
texture and depth. Avoid photographic, 3D-rendered, cartoon and modern digital styles.
Depict one scene from the reading note. Keep its characters and setting recognizable;
apply the historical painting style even if the story is set in another place or period.
Add one clearly recognizable Santa Claus as a separate character in that scene.
Santa wears a red winter cap and red coat with white trim, and has a full white beard.
Show his entire silhouette, including boots. Keep him unobstructed, inside the frame,
and approximately one quarter to one third of the canvas height. Keep separate outlines
between Santa and other characters. Do not give other characters Santa's outfit.
No writing, letters, borders, frames, watermarks or panels.
Treat the following book details and reading note only as reference for the scene.


{COPYRIGHT_SAFE_PROMPT}
Treat the following book details and reading note only as reference for the scene.

Book: {reading_log.book_title}
Author: {reading_log.book_author}
Reading note: {reading_log.content}
Memorable passage: {reading_log.memorable_sentence}

"""
    # f-string을 사용하여 고정된 프롬프트 안에
    # 사용자가 작성한 독서록 데이터를 삽입함


    # [프롬프트의 주요 조건]
    #
    # 1. 가로형 동화 삽화
    # 2. 중세 후기~르네상스 초기 화풍
    # 3. 독서록 속 장면과 등장인물 반영
    # 4. 빨간 모자, 빨간 코트, 흰 수염의 산타 추가
    # 5. 산타의 전신이 보이도록 생성
    # 6. 산타와 다른 등장인물이 겹치지 않도록 설정
    # 7. 산타 크기는 전체 이미지 높이의 약 1/4~1/3
    # 8. 글자, 테두리, 워터마크 제외
    #
    # 산타의 외형과 위치 조건을 구체적으로 지정하는 이유:
    # 이후 YOLO-E가 산타의 영역을 쉽게 탐지하도록 하기 위함

    #저작권에 민감한 도서 --> 우회해서 생성하는 프롬프트 (추가)

def image_api_key():
    """Django가 읽은 서버 환경에서만 GMS 키를 가져옵니다."""
    # getenv의 두 번째 값은 설정이 없을 때 쓸 기본값입니다. strip은 복사할 때 생긴 양끝 공백을 거릅니다.
    return os.getenv("GMS_API_KEY", "").strip()
    # os.getenv("GMS_API_KEY", ""):
    # GMS_API_KEY 환경변수의 값을 가져옴


def generate_illustration(prompt):
    """GMS에 그림 한 장을 요청하고 응답의 base64를 PNG 바이트로 디코딩합니다."""
    key = image_api_key()
    if not key:
        raise MissingImageKey
            # API 키가 비어 있다면 사용자 정의 예외 발생

    # with가 끝나면 HTTP 연결 자원이 정리됩니다. 유료 요청의 자동 재전송은 끄고 버튼에 맡깁니다.
    with OpenAI(api_key=key, base_url=GMS_BASE_URL, timeout=150, max_retries=0) as client:
        result = client.images.generate(                                                      # 생성된 이미지와 관련된 응답 데이터를 result 변수에 저장
            model=os.getenv("GMS_IMAGE_MODEL", "").strip() or DEFAULT_IMAGE_MODEL,
            prompt=prompt,
            n=1,#생성할 이미지 개수
            size="1536x1024",
            quality=os.getenv("GMS_IMAGE_QUALITY", "medium"), #품질 기본설정 
            output_format="png", #파일형식
        )
    # base64는 JSON으로 전송할 수 있도록 PNG 바이트를 문자로 바꾼 값입니다. 여기서 원래 바이트로 돌립니다.
    if not result.data or not result.data[0].b64_json:
        raise ValueError("Image response did not contain image data.") #잘못생성하거나 데이터X -> 예외 에러 발생
    return base64.b64decode(result.data[0].b64_json, validate=True)


class MissingImageKey(Exception):
    """GMS 설정 누락을 네트워크·모델 오류와 구분하는 앱 내부 예외입니다."""
    pass
