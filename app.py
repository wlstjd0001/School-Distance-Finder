import streamlit as st
import pandas as pd
import requests
import time
import math
import urllib.parse
import os

# 카카오 REST API 키 설정
KAKAO_API_KEY = "70842dfb34958de6a191e51bb261a831"
HEADERS = {"Authorization": f"KakaoAK {KAKAO_API_KEY}"}

def haversine_distance(lat1, lon1, lat2, lon2):
    """지구 곡률을 고려하여 두 좌표 간의 정확한 직선거리(km)를 계산"""
    R = 6371.0
    lat1_rad, lon1_rad = math.radians(lat1), math.radians(lon1)
    lat2_rad, lon2_rad = math.radians(lat2), math.radians(lon2)
    
    dlat = lat2_rad - lat1_rad
    dlon = lon2_rad - lon1_rad
    
    a = math.sin(dlat / 2)**2 + math.cos(lat1_rad) * math.cos(lat2_rad) * math.sin(dlon / 2)**2
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return R * c

def address_to_coords(address):
    """주소를 좌표로 변환"""
    url = f"https://dapi.kakao.com/v2/local/search/address.json?query={address}"
    try:
        response = requests.get(url, headers=HEADERS)
        if response.status_code == 200:
            result = response.json()
            if result.get('documents'):
                lon = float(result['documents'][0]['x'])
                lat = float(result['documents'][0]['y'])
                return lon, lat
    except:
        pass
    return None, None

def get_driving_info(origin_lon, origin_lat, dest_lon, dest_lat):
    """자동차 주행 거리 계산"""
    origin = f"{origin_lon},{origin_lat}"
    destination = f"{dest_lon},{dest_lat}"
    url = f"https://apis-navi.kakaomobility.com/v1/directions?origin={origin}&destination={destination}&priority=RECOMMEND"
    try:
        response = requests.get(url, headers=HEADERS)
        if response.status_code == 200:
            result = response.json()
            if "routes" in result and result["routes"]:
                summary = result["routes"][0]["summary"]
                return summary["distance"], summary["duration"]
    except:
        pass
    return None, None

def load_combined_data(school_level, check_installed, check_not_installed):
    """조건에 맞는 CSV 동적 로드"""
    files_to_load = []
    if check_installed:
        files_to_load.append({"name": f"{school_level}_설치.csv", "type": "특수학급 설치"})
    if check_not_installed:
        files_to_load.append({"name": f"{school_level}_미설치.csv", "type": "특수학급 미설치"})
        
    combined_df = []
    for file_info in files_to_load:
        file_name = file_info["name"]
        status_type = file_info["type"]
        if os.path.exists(file_name):
            try:
                temp_df = pd.read_csv(file_name, encoding='utf-8-sig')
            except:
                temp_df = pd.read_csv(file_name, encoding='cp949')
            temp_df['구분'] = status_type
            combined_df.append(temp_df)
        else:
            st.error(f"❌ 바탕화면에 '{file_name}' 파일이 없습니다. 파일 위치와 이름을 확인해주세요.")
            return None
            
    if combined_df:
        return pd.concat(combined_df, ignore_index=True)
    return None

# --- 웹 화면 구성 시작 ---
st.set_page_config(page_title="통학구역 맞춤형 거리 측정기", layout="wide") 

st.title("🏫 맞춤형 통학(등/하교) 거리 측정 서비스")
st.caption("학교급, 특수학급 설치 여부, 그리고 등/하교 방향을 선택하여 최적 통학 거리를 계산합니다.")

st.subheader("🛠️ 검색 조건 설정")
col_ui1, col_ui2, col_ui3 = st.columns(3)

with col_ui1:
    selected_level = st.radio("1단계: 학교급 선택", ["유치원", "초등학교", "중학교", "고등학교"])

with col_ui2:
    st.write("2단계: 특수학급 여부 (중복 가능)")
    opt_installed = st.checkbox("특수학급 설치교 포함", value=True)
    opt_not_installed = st.checkbox("특수학급 미설치교 포함", value=False)

with col_ui3:
    direction_opt = st.radio("3단계: 경로 방향 선택", ["하교 (학교 ➔ 자택)", "등교 (자택 ➔ 학교)"])

user_input = st.text_input(
    "📍 자택(검색 기준) 주소를 입력하세요 (정밀 측정을 위해 '동 번호'까지 써주세요):", 
    placeholder="예: 경기도 남양주시 경춘로 520 101동"
)

if st.button("🔍 맞춤형 검색 결과 보기", type="primary"):
    if not user_input.strip():
        st.warning("주소를 입력해 주세요.")
    elif not opt_installed and not opt_not_installed:
        st.warning("특수학급 설치 또는 미설치 중 최소 하나 이상은 체크하셔야 합니다.")
    else:
        # 안내 문구에 16곳 검사 및 약 8초 소요 명시
        with st.spinner(f"🚗 분석 중입니다..."):
            user_lon, user_lat = address_to_coords(user_input)
            
            if not user_lon or not user_lat:
                st.error("입력하신 주소를 찾을 수 없습니다. 정확한 주소인지 확인해 주세요.")
            else:
                df = load_combined_data(selected_level, opt_installed, opt_not_installed)
                
                if df is not None and not df.empty:
                    try:
                        # 결측치 제거
                        df['위도'] = pd.to_numeric(df['위도'], errors='coerce')
                        df['경도'] = pd.to_numeric(df['경도'], errors='coerce')
                        df = df.dropna(subset=['위도', '경도'])
                        
                        # 수학적 직선거리 먼저 계산
                        df['도보 직선거리(km)'] = df.apply(lambda row: haversine_distance(user_lat, user_lon, row['위도'], row['경도']), axis=1)
                        
                        # 상위 16곳으로 후보군 확대
                        top_candidates = df.sort_values(by='도보 직선거리(km)').head(16).copy()
                        
                        driving_distances = []
                        driving_durations = []
                        kakao_car_urls, kakao_traffic_urls, naver_car_urls = [], [], []
                        kakao_walk_urls, naver_walk_urls = [], []
                        u_name_enc = urllib.parse.quote(user_input)
                        
                        # 16곳에 대해서 길찾기 요청 진행 (16번 * 0.5초 = 총 8초 소요)
                        for idx, row in top_candidates.iterrows():
                            s_lat = float(row['위도'])
                            s_lon = float(row['경도'])
                            s_name = row['학교명']
                            s_name_enc = urllib.parse.quote(s_name)
                            
                            if direction_opt == "하교 (학교 ➔ 자택)":
                                o_lon, o_lat, o_name_enc = s_lon, s_lat, s_name_enc
                                d_lon, d_lat, d_name_enc = user_lon, user_lat, u_name_enc
                            else:
                                o_lon, o_lat, o_name_enc = user_lon, user_lat, u_name_enc
                                d_lon, d_lat, d_name_enc = s_lon, s_lat, s_name_enc
                            
                            # 자동차 거리 계산
                            d_dist, d_dur = get_driving_info(o_lon, o_lat, d_lon, d_lat)
                            if d_dist is not None:
                                driving_distances.append(d_dist / 1000)
                                driving_durations.append(round(d_dur / 60))
                            else:
                                driving_distances.append(float('inf'))
                                driving_durations.append(float('inf'))
                            
                            # URL 생성
                            k_car = f"https://map.kakao.com/link/by/car/{o_name_enc},{o_lat},{o_lon}/{d_name_enc},{d_lat},{d_lon}"
                            k_walk = f"https://map.kakao.com/link/by/walk/{o_name_enc},{o_lat},{o_lon}/{d_name_enc},{d_lat},{d_lon}"
                            k_traffic = f"https://map.kakao.com/link/by/traffic/{o_name_enc},{o_lat},{o_lon}/{d_name_enc},{d_lat},{d_lon}"
                            n_car = f"https://map.naver.com/p/directions/{o_lon},{o_lat},{o_name_enc},,/{d_lon},{d_lat},{d_name_enc},,/-/car?c=15,0,0,0,dh"
                            n_walk = f"https://map.naver.com/p/directions/{o_lon},{o_lat},{o_name_enc},,/{d_lon},{d_lat},{d_name_enc},,/-/walk?c=15,0,0,0,dh"
                            
                            kakao_car_urls.append(k_car)
                            kakao_walk_urls.append(k_walk)
                            kakao_traffic_urls.append(k_traffic)
                            naver_car_urls.append(n_car)
                            naver_walk_urls.append(n_walk)
                            
                            # 카카오 서버가 매크로로 인지하지 못하도록 확실한 0.5초 대기 시간 부여
                            time.sleep(0.5)
                        
                        top_candidates['자동차 주행거리(km)'] = driving_distances
                        top_candidates['예상 소요시간(분)_차량'] = driving_durations
                        top_candidates['예상 소요시간(분)_도보'] = [round(w * 15) for w in top_candidates['도보 직선거리(km)']]
                        top_candidates['카카오맵 경로_차'] = kakao_car_urls
                        top_candidates['카카오 대중교통'] = kakao_traffic_urls
                        top_candidates['네이버 지도 경로_차'] = naver_car_urls
                        top_candidates['카카오맵 경로_도보'] = kakao_walk_urls
                        top_candidates['네이버 지도 경로_도보'] = naver_walk_urls
                        
                        # 16개 중에서 자동차 주행거리 기준 찐 상위 6곳 산출
                        top6_driving = top_candidates.sort_values(by='자동차 주행거리(km)').head(6).reset_index(drop=True)
                        top6_driving.index = top6_driving.index + 1
                        
                        top6_driving['자동차 주행거리(km)'] = top6_driving['자동차 주행거리(km)'].apply(
                            lambda x: "서버 미응답" if x == float('inf') else round(x, 2)
                        )
                        top6_driving['예상 소요시간(분)'] = top6_driving['예상 소요시간(분)_차량'].apply(
                            lambda x: "서버 미응답" if x == float('inf') else int(x)
                        )
                        top6_driving = top6_driving.rename(columns={
                            '카카오맵 경로_차': '카카오맵 경로',
                            '네이버 지도 경로_차': '네이버 지도 경로'
                        })
                        
                        # 16개 중에서 도보 직선거리 기준 상위 6곳 산출
                        top6_walking = top_candidates.sort_values(by='도보 직선거리(km)').head(6).reset_index(drop=True)
                        top6_walking.index = top6_walking.index + 1
                        
                        top6_walking['도보 직선거리(km)'] = [round(w, 2) for w in top6_walking['도보 직선거리(km)']]
                        top6_walking = top6_walking.rename(columns={
                            '예상 소요시간(분)_도보': '예상 소요시간(분)',
                            '카카오맵 경로_도보': '카카오맵 경로',
                            '네이버 지도 경로_도보': '네이버 지도 경로'
                        })
                        
                        st.success(f"✨ {direction_opt} 방향으로 검색 및 매칭이 완료되었습니다!")
                        
                        tab1, tab2 = st.tabs(["🚗 자동차 통학 기준 결과", "🚶‍♂️ 도보 통학 기준 결과"])
                        
                        cols_car = ['학교명', '구분', '주소', '자동차 주행거리(km)', '예상 소요시간(분)', '카카오맵 경로', '카카오 대중교통', '네이버 지도 경로']
                        cols_walk = ['학교명', '구분', '주소', '도보 직선거리(km)', '예상 소요시간(분)', '카카오맵 경로', '네이버 지도 경로']
                        
                        with tab1:
                            st.info("⚠️ **유의사항:** 본 서비스에서 산출된 주행 거리는 참고용 기초 자료입니다. 실제 교통 상황에 따라 차이가 발생할 수 있으니, **반드시 우측 표의 [지도 열기] 링크를 클릭하여 실시간 거리를 최종 확인**해 주시기 바랍니다.")
                            st.subheader(f"📋 {selected_level} 자동차 검색 결과 (상위 6곳)")
                            st.dataframe(
                                top6_driving[cols_car],
                                column_config={
                                    "카카오맵 경로": st.column_config.LinkColumn("카카오맵", display_text="🚗 카카오 열기"),
                                    "카카오 대중교통": st.column_config.LinkColumn("대중교통 검색", display_text="🚌 카카오 열기"),
                                    "네이버 지도 경로": st.column_config.LinkColumn("네이버 지도", display_text="🚗 네이버 열기")
                                },
                                use_container_width=True
                            )
                            
                        with tab2:
                            st.info("⚠️ **유의사항:** 본 서비스에서 산출된 도보 거리는 지도상 직선거리 기준입니다. 골목길이나 횡단보도가 반영된 실제 보행 정보는 **반드시 우측 표의 [지도 열기] 링크를 클릭하여 최종 확인**해 주시기 바랍니다.")
                            st.subheader(f"📋 {selected_level} 도보 검색 결과 (상위 6곳)")
                            st.dataframe(
                                top6_walking[cols_walk],
                                column_config={
                                    "카카오맵 경로": st.column_config.LinkColumn("카카오맵", display_text="🚶‍♂️ 카카오 열기"),
                                    "네이버 지도 경로": st.column_config.LinkColumn("네이버 지도", display_text="🚶‍♂️ 네이버 열기")
                                },
                                use_container_width=True
                            )
                            
                    except Exception as e:
                        st.error(f"데이터 계산 중 에러가 발생했습니다: {e}")