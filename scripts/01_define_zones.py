"""
01_define_zones.py
===================
판교/청라 분석 구역계(zone)를 정의하고 GeoJSON으로 저장한다.

[판교]
- VWorld 토지이용계획정보(LT_C_LHBLPN) blocktype 중 업무시설 클러스터
  2개(판교로축 + 삼평동축)의 실제 필지 폴리곤 외곽선을 사용.
- 중심상업지구(블록 1·2)는 "업무지구" 정의에서 제외하여 비교 대상을 좁힘.
- 사용자가 QGIS/geojson.io에서 직접 확정한 최종본: pangyo_final.geojson

[청라]
- IFEZ 청라 도시계획 안내도(2025.11 발행)에서 "국제업무단지(예정)" +
  "국제금융단지(예정)" 점선 경계 내부의 실제 지번 16개를 VWorld
  지오코더(getcoord)로 좌표 검증한 뒤, 같은 지번들의 VWorld
  토지이용계획도 폴리곤(LT_C_LHBLPN)을 합집합(union)하여 구역계로 사용.
- 지번 목록: 86-1, 86-6, 87-1, 90-1, 90-5, 91-1, 92-1, 92-2, 92-6,
             92-10, 92-17, 93-2, 93-3, 93-4, 94-1, 94-2

실행 결과: data/pangyo_zone.geojson, data/cheongna_zone.geojson
"""
import json
from pyproj import Transformer
from shapely.geometry import shape, mapping
from shapely.ops import unary_union, transform

TRANSFORMER_TO_4326 = Transformer.from_crs("EPSG:5179", "EPSG:4326", always_xy=True)

# 청라 구역계를 구성하는 16개 필지의 VWorld LT_C_LHBLPN id
# (BOX(922098,1947989,923381,1949104) EPSG:5179 조회 결과에서 추출)
CHEONGNA_PARCEL_IDS_BIZ = [
    "LT_C_LHBLPN.98285", "LT_C_LHBLPN.35287", "LT_C_LHBLPN.123152",
    "LT_C_LHBLPN.124312", "LT_C_LHBLPN.124833", "LT_C_LHBLPN.127748",
    "LT_C_LHBLPN.127988", "LT_C_LHBLPN.127865", "LT_C_LHBLPN.124409",
    "LT_C_LHBLPN.127807", "LT_C_LHBLPN.127927", "LT_C_LHBLPN.123151",
    "LT_C_LHBLPN.127806",
]  # 국제업무단지(예정) 13필지
CHEONGNA_PARCEL_IDS_FIN = [
    "LT_C_LHBLPN.121943", "LT_C_LHBLPN.123100", "LT_C_LHBLPN.34843",
]  # 국제금융단지(예정) 3필지 (93-2/93-3/93-4는 하나의 폴리곤으로 합쳐져 있음)


def build_cheongna_zone(vworld_geojson_path: str, out_path: str):
    """VWorld LT_C_LHBLPN bbox 조회 원본(raw 5179 좌표 GeoJSON과 동일 스키마)에서
    위 id들을 골라 합집합하여 청라 구역계를 만든다."""
    with open(vworld_geojson_path, encoding="utf-8") as f:
        data = json.load(f)
    features = {ft["id"]: ft for ft in data["response"]["result"]["featureCollection"]["features"]}

    geoms_5179 = [shape(features[i]["geometry"]) for i in CHEONGNA_PARCEL_IDS_BIZ + CHEONGNA_PARCEL_IDS_FIN]
    merged_5179 = unary_union(geoms_5179)
    merged_4326 = transform(lambda x, y: TRANSFORMER_TO_4326.transform(x, y), merged_5179)

    out = {
        "type": "FeatureCollection",
        "features": [{
            "type": "Feature",
            "properties": {
                "name": "청라_국제업무금융단지_분석구역계_FINAL",
                "area_m2": round(merged_5179.area, 1),
                "method": "국제업무단지(13필지)+국제금융단지(3필지) 실제 토지이용계획도 폴리곤 병합",
            },
            "geometry": mapping(merged_4326),
        }],
    }
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False)
    print(f"청라 구역계 면적: {merged_5179.area:.1f} m2 -> {out_path}")


if __name__ == "__main__":
    # 판교는 pangyo_final.geojson(이미 확정된 외부 산출물)을 그대로
    # data/pangyo_zone.geojson 으로 복사해 사용한다.
    #
    # 청라는 아래와 같이 VWorld bbox 원본 응답 파일을 입력으로 build_cheongna_zone()을 호출한다.
    # build_cheongna_zone("raw/cheongna_lhblpn_bbox.json", "../data/cheongna_zone.geojson")
    print(__doc__)
