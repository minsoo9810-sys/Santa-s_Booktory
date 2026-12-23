"""삽화에서 산타를 찾고 브라우저와 Django가 함께 쓰는 클릭 좌표를 만듭니다.

전체 그림을 먼저 검사합니다. 산타 후보가 없거나 점수가 낮을 때만
서로 겹치는 네 구역을 크게 보며, 구역 좌표는 원본 기준으로 되돌립니다.
"""

"""
-탐색 과정
전체검사
확대검사(우상, 우하, 좌상, 좌하 4번)
총 5번 검사 진행
1. 전체검사에서 충분히 높게 나오거나( 이경우엔 확대검사 생략)
2. 확대검사에서 충분히 높게 나오거나
3. 5번에 걸친 검사에서 2번 이상 중복되어 탐지되거나
4. 낮은 신뢰도지만 색상 검증을 통과하면
산타 후보로 선정된다.
이 산타후보들을 뒤에서 따로 검증하여 산타인지 아닌지 최종 확정짓는다.
기존에는 조건을 만족하는 첫번째 후보가 나오면 바로 반환하고 종료하였다.

load_santa_model()	산타의 특징을 알고 있는 모델 불러오기.
YOLOE의 학습된 모델과 가중치를 가져온다.
SANTA_CLASSES + OTHER_CLASSES를 찾는다.

dectect_santa()		탐색
imgsz : 모델이 검사할 때 사용하는 입력 이미지 크기
conf : 이 신뢰도 미만의 탐지 결과는 버림
agnostic_nms : 서로 다른 클래스의 중복 탐지 결과도 제거할지 말지 (True면 제거)
max_det : 이미지 한 장 당 최대 탐지 개수

_image_tiles()		그림의 일부를 잘라서 확대

_find_candidate()		탐지된 객체가 산타 후보인지 검사한다.
1. 산타로 분류됐는가?
2. 확대 탐지 시, 몸이 잘리지 않았는가?
3. 마스크가 충분히 크고 유효한가?
4. 윤곽선 좌표로 변환할 수 있는가?

_mask_polygons()		산타 세그멘테이션 윤곽선 그리기
bounds()	산타 바운딩 박스 좌표
contains()	클릭 위치가 산타 영역 안쪽인지 확인

-주요 신뢰도 파라미터
DEFAULT_CONF : YOLOE가 객체를 찾는 신뢰도
FULL_IMAGE_CONFIDENT : 전체 검사에서 산타를 확정하는 기준
TILE_CONFIDENCE: 확대 검사에서 산타를 확정하는 기준
COLOR_RESCUE_MIN_CONF : 색상 검증으로 산타를 확정하는 기준

IoU : 두 사각형의 겹치는 수치.
IoU가 0.45 이상이면 동일 인물로 본다.

HSV 색상 검증 : 빨간 옷, 흰 수염 등 색상 특징 활용

모든 산타 후보 수집, IoU로 같은 산타끼리 묶은 뒤 각 윤곽을 반환

잘린 후보는 즉시 폐기하지 않고 낮은 우선순위로 보관 이 낫겠다.
중앙 구역을 추가하여 총 5개 구역 검사
TILE_FRACTION을 0.70으로 증가시켜 중첩 영역 확보
"""

"""
실험1. CLASSES
SANTA_CLASSES 5개 + OTHER_CLASSES 1개       X
SANTA_CLASSES 4개 + OTHER_CLASSES 0개       O
SANTA_CLASSES 산타클로스만 + OTHER_CLASSES 0개      X
SANTA_CLASSES Santa Claus, person in Santa Claus costume + OTHER_CLASSES 0개 X
SANTA_CLASSES Santa Claus, side view of Santa Claus, back view of Santa Claus + OTHER_CLASSES 0개 X

실험2. Confidences
YOLOE_CONF 0.2 -> 0.1
FULL_IMAGE_CONFIDENT 0.35 -> 0.5 -> 0.35
TILE_CONFIDENCE 0.40 -> 0.30 -> 0.20
COLOR_RESCUE_MIN_CONF X

실험3. 탐지 성능
전체 imgsz 768-> 1024
확대 imgsz 640 -> 768
agnostic_nms True -> False 서로 다른 클래스 후보 제거 완화
max_det 10 -> 30

실험 4. 탐지 영역
5 -> 6 (확대 중앙 영역)

실험 5. 최소 마스크 면적 비율
0.001 -> 0.0005
"""



import os       # 환경변수에서 YOLO-E 모델 설정을 가져오기 위해 사용
from functools import cache # 함수의 실행 결과를 기억해 두는 기능(cache) 그래서 yoloE모델을 요청마다 다시 불러오지않도록
from threading import Lock #Lock은 여러 요청이 동시에 동일한 ai 모델을 사용하는 것을 방지
from pathlib import Path

_inference_lock = Lock()        # AI 모델 추론 작업에 사용할 잠금 객체

# YOLO-E가 산타로 인식해야 하는 대상 = 텍스트를 이용해 탐지 대상을 지정할 수 있음

SANTA_CLASSES = ["Santa Claus",
                                #산타를 지금 빨간 산타복과 흰 수염을 가진 사람으로 지정

    # 옆모습 산타
    "side view of Santa Claus",
    "Santa Claus in profile",

    # 뒷모습 산타
    "back view of Santa Claus",
    ] 

OTHER_CLASSES = []
#산타와 구별하는 다른 일반 등장인물 = 겨울 옷 입은 사람 등...

# 전체 이미지에서 산타를 탐지했을 때 결과를 바로 채택할 신뢰도 기준
FULL_IMAGE_CONFIDENT = 0.35 #0.35-->0.50
# 이미지를 잘라 확대 탐지할 때 사용할 신뢰도 기준
TILE_CONFIDENCE = 0.20 #0.40-->0.30 
# 원본 이미지의 가로와 세로를 각각 64% 크기로 자름 = 네 구역이 서로 겹치도록 하기 위한 설정...
TILE_FRACTION = 0.64 #0.64-->0.60 

# 3. load_santa_model() : YOLO-E 모델 불러오기
@cache
def load_santa_model():
    """가중치와 텍스트로 지정한 클래스를 최초 한 번만 읽습니다.

    @cache는 이미 만들어 둔 모델 객체를 다음 호출에서도 반환하는 데코레이터입니다.
    set_classes에 적는 문구는 YOLO‑E가 찾을 대상을 텍스트로 지정하는 프롬프트입니다.
    """
    import torch
    from ultralytics import YOLOE

    if os.getenv("YOLOE_DEVICE", "cpu").lower() == "cpu":
        torch.set_num_threads(max(1, int(os.getenv("YOLOE_CPU_THREADS", "2"))))

    model = YOLOE(os.getenv("YOLOE_WEIGHTS", "yoloe-26s-seg.pt"))
    classes = SANTA_CLASSES + OTHER_CLASSES

    # 텍스트 임베딩은 현재 가중치와 클래스 문구로 미리 생성한 결과입니다.
    # 배포 서버에서는 242 MiB MobileCLIP 가중치의 다운로드/로딩을 피합니다.
    prompt_cache = Path(__file__).with_name("santa_prompts.npz")
    if prompt_cache.is_file():
        model.load_prompt_embeddings(prompt_cache)
        names = list(model.names.values()) if isinstance(model.names, dict) else list(model.names)
        if names != classes:
            raise ValueError("santa_prompts.npz does not match the current classes; regenerate it.")
    else:
        # 개발 환경에서 캐시 없이 실험할 때에는 기존 동작 유지.
        model.set_classes(classes)
    return model


def _image_tiles(image):
    """겹치도록 네 귀퉁이에서 잘라낸 그림과 각 그림의 원본 시작점(left, top)을 반환합니다."""
    #- 왜 겹치게 자르나요? 정확히 4등분하면 경계에 있는 산타의 몸이 반으로 잘릴 수 있기 때문입니다.
    width, height = image.size
    tile_width = max(1, round(width * TILE_FRACTION))
    tile_height = max(1, round(height * TILE_FRACTION))

    # 64% 폭과 높이로 자르면 가운데가 서로 겹쳐, 화면 중앙에 걸친 산타를 한 구역에서 볼 수 있습니다.
    origins = [
    (0, 0),
    (width - tile_width, 0),
    (0, height - tile_height),
    (width - tile_width, height - tile_height),
    ((width - tile_width) // 2,
     (height - tile_height) // 2)
    ]

    return [
        ((left, top), image.crop(
            (left, top, left + tile_width, top + tile_height)
        ))
        for left, top in origins
    ]
        # 시작 좌표를 함께 반환하는 이유:
    # 잘라낸 이미지에서 발견한 산타 좌표를
    # 나중에 원본 이미지 좌표로 변환하기 위함


def _mask_polygons(mask, image_size, origin): # >>> _mask_polygons() : 산타 윤곽선 좌표 추출
    """OpenCV로 마스크의 바깥 윤곽과 구멍을 찾고 원본의 비율 좌표로 변환합니다."""
    import cv2     # OpenCV 이미지 처리 라이브러리

    width, height = image_size
    left, top = origin

        # 일반적으로:
    # 1 = 산타 영역
    # 0 = 산타가 아닌 영역

    if mask.sum() < height * width * 0.0005:  #산타로 판단한 픽셀 수가 원본 이미지 전체 면적의 0.005%보다 작으면
        return [] #유효한 탐지 결과로 사용하지 않는다.

    # RETR_TREE에는 산타 팔 사이처럼 비어 있는 내부의 윤곽도 포함됩니다. '_'는 쓰지 않는 계층 정보입니다.
    contours, _ = cv2.findContours(mask, cv2.RETR_TREE, cv2.CHAIN_APPROX_SIMPLE)
    polygons = []    # 최종 윤곽선 좌표를 저장할 리스트

    for contour in contours: #발견한 윤곽선을 하나씩 처리한다.
        if cv2.contourArea(contour) < 8: #만약 윤곽선 내부 면적이 8픽셀보다 작으면 제외
            continue #작은 잡음영역을 제거하기위한 일반적 기준
        # 자잘한 픽셀 꼭짓점을 간단한 선분으로 가까이 표현해 API 응답 크기를 줄입니다.
        simplified = cv2.approxPolyDP(contour, max(0.75, min(mask.shape) * 0.001), True) #산타의 복잡한 윤곽선을 얼마나 단순화할 것인지 결정하는 값
        #이미지 크기에 비례하여 단순화 정도를 조절하되, 너무 작은 값이 설정되지 않도록 max()를 사용한 것
        points = simplified.reshape(-1, 2)         # 좌표 데이터를 [x, y] 형태로 재구성
        #- -1 : 행의 개수는 NumPy가 알아서 계산해라. / 2 : 한 행에는 반드시 2개의 값을 넣어라. (x, y)
        #NumPy의 reshape()에서 -1은 자동으로 크기를 계산하라는 약속된 문법== 지정. 즉 random행, 2열 이 반복 생성됨.
        if len(points) >= 3:        # 다각형을 만들려면 최소 3개의 점이 필요
            # 구역에서 찾은 점에 자른 위치를 더한 뒤 원본 크기로 나눕니다. 전체 그림이면 origin이 (0, 0)입니다.
            polygons.append([
                [round((x + left) / width, 5), round((y + top) / height, 5)]
                for x, y in points.tolist()
            ])
    return polygons         # 산타의 전체 윤곽선 좌표 반환

   # 잘라낸 이미지에서 발견한 좌표에 원본 시작 좌표를 더함
   # 이후 원본 이미지의 크기로 나누어 0~1 사이의 비율 좌표로 변환

# 자 이제 _find_candidate() : 가장 적절한 산타 후보 선택!!!!!

    # result.boxes : 탐지한 대상의 사각형 정보
    # result.masks : 탐지한 대상의 실루엣 정보
    #
    # 둘 중 하나라도 없다면 유효한 후보 없음
def _find_candidate(result, image_size, origin=(0, 0)):
    """산타 분류 결과 중 클릭 가능한 가장 높은 신뢰도의 마스크 하나를 고릅니다."""
    if result.boxes is None or result.masks is None:
        return None

    image_width, image_height = image_size      # 원본 이미지 크기
    left, top = origin
    # retina_masks=True이므로 마스크의 마지막 두 축은 모델 내부 크기와 관계없이 입력 그림의 높이·너비입니다.
    height, width = result.masks.data.shape[-2:]
    # 신뢰도가 높은 대상부터 검사 -- 각 탐지 대상의 신뢰도 점수에서 신뢰도가 높은순서대로 인덱스를 정렬
    for index in result.boxes.conf.argsort(descending=True).tolist():
        # Tensor 데이터를 Python 리스트로 변환
        # 프롬프트를 넣은 순서가 클래스 ID입니다. 산타 문구들이 먼저 들어갔으므로 이후 ID는 무시합니다.
        
        # 클래스 ID가 2 이상이면
        # 산타가 아니므로 다음 후보 검사
        if int(result.boxes.cls[index].item()) >= len(SANTA_CLASSES):
            continue

        # 사각형 좌표 확인
        #  잘려 있는 산타 후보 제외
        
        # 이미지를 네 구역으로 잘랐을 때
        # 산타의 몸 일부가 구역 밖에 있을 수 있음
        #
        # 잘라낸 구역의 내부 경계에
        # 탐지 대상이 4픽셀 미만으로 가까우면
        # 산타가 잘렸을 가능성이 있다고 판단
        #
        # 원본 이미지 자체의 바깥 경계는
        # 이 검사에서 제외함
        x1, y1, x2, y2 = result.boxes.xyxy[index].tolist()
        # 원본 그림 밖이 아닌, 잘라 놓은 구역 내부 경계에 닿으면 산타가 잘렸을 수 있어 다른 구역을 봅니다.
        touches_crop_edge = (
            (left > 0 and x1 < 4)
            or (top > 0 and y1 < 4)
            or (left + width < image_width and width - x2 < 4)
            or (top + height < image_height and height - y2 < 4)
        )
        if touches_crop_edge:
            continue
            #그래서 이게 그 잘린 부분을 공식으로 계산해서 , 잘린 후보라면 다음 후보를 검사하도록 함.

        # 예측 결과의 같은 index에 같은 인물의 박스와 마스크가 있습니다. OpenCV에 넘길 CPU 배열로 변환합니다.
        mask = result.masks.data[index].byte().cpu().numpy()
        # 산타 마스크를 윤곽선 좌표로 변환
        polygons = _mask_polygons(mask, image_size, origin)
        if polygons: #만약 유효한 윤곽선이 존재하면 신뢰도와 윤곽선 좌표를 함께 반환하도록.
            return float(result.boxes.conf[index].item()), polygons
    return None #만약 모든 후보를 다 검사했는데 유효한 산타가 없으면 NONE반환.

#전체 산타탐지를 실행한다. 
def detect_santa(rgb): #RGB는 View.py에서 전달받은 이미지를 의미
    """전체 그림과 필요한 경우 확대 구역을 분석해 정규화된 실루엣 배열을 반환합니다."""
    confidence = float(os.getenv("YOLOE_CONF", "0.10")) #환경변수에서 기본 탐지 신뢰도가져오고 별도 설정이 없다면 0.20 사용
    # **options는 사전의 값들을 predict의 이름 있는 매개변수로 풀어 전달합니다.
    options = {
        "device": os.getenv("YOLOE_DEVICE", "cpu"), #별도설정이없다면 cpu사용
        "retina_masks": True,#입력크기에 맞는 마스크반환
        "agnostic_nms": False, #클래스가 달라도 서로 많이 겹치는 중복탐지 후보를 제거한다.
        "max_det": 30,#이미지당 최대 탐지대상 개수는 10개로 지정
        "verbose": False, #불필요한 추론로그 출력을 제한. 
    }

    # 같은 모델 객체를 Django의 여러 요청이 공유합니다. 두 predict 호출이 같은 객체에서 겹치지 않게 잠급니다.
    with _inference_lock:    # with 블록이 끝나면 잠금이 자동 해제됨
        model = load_santa_model()
        whole = model.predict(source=rgb, imgsz=1024, conf=confidence, **options)[0]
        #predict는 ai모델을 사용해서 이미지분석을 하는거고, 추론입력크기는 768(기본), conf = 기본 신뢰도기준, [0]은 이미지한장의 첫번째 추론 결과 
        candidate = _find_candidate(whole, rgb.size) #전체 이미지에서 적절한 산타후보 찾기
        if candidate and candidate[0] >= FULL_IMAGE_CONFIDENT:
            return candidate[1]
        # ▲ 후보가 존재하고 신뢰도가 0.35 이상이면
        # 추가 분석 없이 윤곽선 좌표 반환
        #
        # candidate[0] : 신뢰도
        # candidate[1] : 윤곽선 좌표

        # 전체 검사 결과의 Tensor를 메모리에서 먼저 해제합니다.
        del whole

        # 5개 확대 구역을 한꺼번에 추론하면 RAM 사용량이 크게 증가합니다.
        # 같은 입력 크기와 conf를 유지하면서 한 장씩 추론·검증·해제합니다.
        for origin, tile in _image_tiles(rgb):
            result = model.predict(
                source=tile, imgsz=768,
                conf=max(confidence, TILE_CONFIDENCE), **options
            )[0]
            alternative = _find_candidate(result, rgb.size, origin)
            if alternative and (candidate is None or alternative[0] > candidate[0]):
                candidate = alternative
            del result
    return candidate[1] if candidate else []
#최종 후보가 있으면 윤곽선 좌표를 반환하고 후보가 없으면 빈 리스트를 반환한다.

def _instances(polygons):
    """기존 단일 산타 데이터와 새 다중 산타 데이터 모두 지원."""

    if not polygons:
        return []

    if isinstance(polygons[0][0][0], (int, float)):
        return [polygons]

    return polygons

def bounds(polygons):#이거는 산타를 감싸는 사각형을 계산하는거
    """모든 점을 감싸는 [왼쪽, 위, 오른쪽, 아래] 비율로 키보드용 탐색 범위를 만듭니다."""
    # 두 for가 있는 컴프리헨션은 각 윤곽에 들어 있는 점들을 평평한 리스트로 모읍니다.
    points = [
        point
        for instance in _instances(polygons)
        for ring in instance
        for point in ring
    ]
    # *는 리스트 요소를 각각의 인자로 펼칩니다. zip(*points)는 점의 x, y를 축별로 모읍니다.
    xs, ys = zip(*points)
        # zip(*points):  # 각 점의 x 좌표와 y 좌표를 분리
    return [min(xs), min(ys), max(xs), max(ys)]
    # 산타 전체를 감싸는 최소 사각형 계산


def _contains_one(polygons, x, y): #이거는 사용자가 산타 이미지를 버튼으로 클릭했는지 검사하는 함수다.
    """오른쪽으로 쏜 수평선이 윤곽을 홀수 번 만나면 클릭을 내부로 봅니다."""
    inside = False #처음에는 그게 외부에 있다고 가정한다. 
    for ring in polygons: #각 윤곽선을 하나씩 검사한다.
        # 마지막 점에서 시작하면 첫 점으로 돌아오는 변도 루프에서 자연스럽게 검사할 수 있습니다.
        previous_x, previous_y = ring[-1] #마지막 꼭짓점을 이전 좌표로 설정한다. 이걸 통해 마지막점과 첫번째 점을 연결하는 다각형의 마지막 변도 검사하기위해서!
        for current_x, current_y in ring:
            # 변의 두 끝이 클릭 높이의 서로 다른 쪽에 있어야 수평선과 만납니다.
            if (current_y > y) != (previous_y > y): #이게 먼말이냐면,,, 이제 수평선과 윤곽선의 교차여부를 묻는건데
                intersection = (previous_x - current_x) * (y - current_y) / (previous_y - current_y) + current_x
                #자 그니까 직선의 방정식을 이용해서 이 교차점의 x좌표를 구합니다.... 

                # 교차 지점이 클릭 위치의 오른쪽이면
                # 내부 여부를 반대로 변경
                if x < intersection:
                    # 내부에 들어갈 때 True, 내부의 구멍을 통과할 때 False로 뒤집힙니다.
                    inside = not inside
            previous_x, previous_y = current_x, current_y
    return inside #내부에 있구나...
    # 즉 이 함수를 통해서 산타를 제대로 눌렀는지 아닌지를 저장하고 이거를 views.py에서 contains를 호출해서 확인하고 가챠를 실행한다.
    
def contains(polygons, x, y):
    return any(
        _contains_one(instance, x, y)
        for instance in _instances(polygons)
    )
    
    