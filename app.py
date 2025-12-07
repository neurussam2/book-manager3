import streamlit as st
import requests
from notion_client import Client
from datetime import datetime
import re
import json

# ============================================================================
# 설정 (API 키와 DB ID를 여기에 입력하세요)
# ============================================================================

# 알라딘 Open API 설정
# Streamlit Cloud Secrets에서 읽기 (배포 시)
# 로컬에서는 .streamlit/secrets.toml 파일 사용
try:
    ALADIN_API_KEY = st.secrets["ALADIN_API_KEY"]
    NOTION_API_KEY = st.secrets["NOTION_API_KEY"]
    NOTION_DATABASE_ID = st.secrets["NOTION_DATABASE_ID"]
except (KeyError, FileNotFoundError):
    # Secrets가 없으면 환경변수 또는 기본값 사용 (로컬 개발용)
    import os
    ALADIN_API_KEY = os.getenv("ALADIN_API_KEY", "ttbroana1457004")
    NOTION_API_KEY = os.getenv("NOTION_API_KEY", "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")
    NOTION_DATABASE_ID = os.getenv("NOTION_DATABASE_ID", "85a7976c41f94e2cb7f758caace15862")

ALADIN_API_URL = "https://www.aladin.co.kr/ttb/api/ItemLookUp.aspx"

# ============================================================================
# 함수 정의
# ============================================================================

def get_book_info(isbn: str) -> dict:
    """
    알라딘 Open API를 사용하여 ISBN으로 도서 정보를 가져옵니다.
    
    Args:
        isbn: 도서 ISBN 번호
        
    Returns:
        도서 정보를 담은 딕셔너리 (성공 시) 또는 None (실패 시)
    """
    if not ALADIN_API_KEY:
        st.error("알라딘 API 키가 설정되지 않았습니다.")
        return None
    
    # 먼저 JSON 형식 시도
    params = {
        "ttbkey": ALADIN_API_KEY,
        "itemIdType": "ISBN",
        "ItemId": isbn,
        "output": "js",
        "Version": "20131101",
        "Cover": "Big"
    }
    
    try:
        response = requests.get(ALADIN_API_URL, params=params, timeout=10)
        response.raise_for_status()
        
        # 응답 텍스트 확인
        response_text = response.text.strip()
        
        # JSONP 형식 처리 (callback 제거)
        json_text = response_text
        if json_text.startswith('callback('):
            json_text = json_text[9:]  # 'callback(' 제거
            if json_text.endswith(');'):
                json_text = json_text[:-2]
            elif json_text.endswith(')'):
                json_text = json_text[:-1]
        
        # JSON 응답 처리
        try:
            data = json.loads(json_text)
            
            # 에러 응답 확인 (JSON 형식이 금지된 경우)
            if 'errorCode' in data or 'errorMessage' in data:
                error_msg = data.get('errorMessage', '알 수 없는 오류')
                if '금지' in error_msg or '금지된' in error_msg:
                    # XML 형식으로 재시도
                    st.info("JSON 형식이 허용되지 않아 XML 형식으로 재시도합니다...")
                    params["output"] = "xml"
                    response = requests.get(ALADIN_API_URL, params=params, timeout=10)
                    response.raise_for_status()
                    
                    # XML 파싱
                    import xml.etree.ElementTree as ET
                    try:
                        root = ET.fromstring(response.text)
                        
                        # XML을 딕셔너리로 변환
                        data = {}
                        items = []
                        
                        # XML 네임스페이스 처리
                        namespaces = {'': ''}  # 기본 네임스페이스
                        
                        # item 요소 찾기
                        for item in root.findall('.//item'):
                            item_dict = {}
                            for child in item:
                                tag = child.tag
                                # 네임스페이스 제거
                                if '}' in tag:
                                    tag = tag.split('}')[1]
                                item_dict[tag] = child.text if child.text else ""
                            if item_dict:  # 빈 딕셔너리가 아닌 경우만 추가
                                items.append(item_dict)
                        
                        data['item'] = items
                        
                        # 디버깅: XML 응답 확인
                        if not items:
                            st.warning(f"XML 응답에서 item을 찾을 수 없습니다. 응답 내용: {response.text[:500]}")
                    except ET.ParseError as e:
                        st.error(f"XML 파싱 오류: {str(e)}")
                        st.error(f"응답 내용: {response.text[:500]}")
                        return None
                else:
                    st.error(f"알라딘 API 오류: {error_msg}")
                    return None
        except (ValueError, json.JSONDecodeError):
            # JSON 파싱 실패 시 XML 형식으로 재시도
            st.info("JSON 파싱 실패, XML 형식으로 재시도합니다...")
            params["output"] = "xml"
            response = requests.get(ALADIN_API_URL, params=params, timeout=10)
            response.raise_for_status()
            
            # XML 파싱
            import xml.etree.ElementTree as ET
            try:
                root = ET.fromstring(response.text)
                
                # XML을 딕셔너리로 변환
                data = {}
                items = []
                
                # item 요소 찾기
                for item in root.findall('.//item'):
                    item_dict = {}
                    for child in item:
                        tag = child.tag
                        # 네임스페이스 제거
                        if '}' in tag:
                            tag = tag.split('}')[1]
                        item_dict[tag] = child.text if child.text else ""
                    if item_dict:  # 빈 딕셔너리가 아닌 경우만 추가
                        items.append(item_dict)
                
                data['item'] = items
                
                # 디버깅: XML 응답 확인
                if not items:
                    st.warning(f"XML 응답에서 item을 찾을 수 없습니다. 응답 내용: {response.text[:500]}")
            except ET.ParseError as e:
                st.error(f"XML 파싱 오류: {str(e)}")
                st.error(f"응답 내용: {response.text[:500]}")
                return None
        
        # 응답 구조 확인
        if not data:
            st.error("알라딘 API에서 빈 응답을 받았습니다.")
            return None
        
        # 에러 응답 확인
        if 'errorCode' in data or 'errorMessage' in data:
            error_msg = data.get('errorMessage', '알 수 없는 오류')
            st.error(f"알라딘 API 오류: {error_msg}")
            return None
        
        # item 배열 확인
        if 'item' not in data:
            st.error("알라딘 API 응답에 'item' 필드가 없습니다.")
            # 디버깅: 응답 구조 확인
            with st.expander("응답 구조 확인"):
                st.json(data)
            return None
        
        items = data.get('item', [])
        if not items or len(items) == 0:
            st.error("도서 정보를 찾을 수 없습니다. ISBN을 확인해주세요.")
            st.info(f"입력한 ISBN: {isbn}")
            # 디버깅: 응답 내용 확인
            with st.expander("응답 내용 확인"):
                st.text(response_text[:1000] if 'response_text' in locals() else str(data))
            return None
        
        item = items[0]
        
        # 필요한 정보 추출
        book_info = {
            "title": item.get("title", ""),
            "author": item.get("author", ""),
            "publisher": item.get("publisher", ""),
            "pub_date": item.get("pubDate", ""),
            "cover_image": item.get("cover", ""),
            "isbn": item.get("isbn", ""),
            "isbn13": item.get("isbn13", ""),
            "link": item.get("link", ""),
            "description": item.get("description", "")
        }
        
        return book_info
        
    except requests.exceptions.RequestException as e:
        st.error(f"알라딘 API 요청 중 오류가 발생했습니다: {str(e)}")
        return None
    except Exception as e:
        st.error(f"도서 정보를 가져오는 중 오류가 발생했습니다: {str(e)}")
        import traceback
        st.error(f"상세 오류: {traceback.format_exc()}")
        return None


def format_pub_date(date_str: str) -> dict:
    """
    출판일 문자열을 Notion Date 형식으로 변환합니다.
    
    Args:
        date_str: 출판일 문자열 (예: "2024-01-15" 또는 "20240115")
        
    Returns:
        Notion Date 형식 딕셔너리
    """
    if not date_str:
        return None
    
    # 날짜 문자열 정리 (공백 제거)
    date_str = date_str.strip()
    
    # 다양한 형식 처리
    try:
        # "2024-01-15" 형식
        if "-" in date_str:
            date_obj = datetime.strptime(date_str.split()[0], "%Y-%m-%d")
        # "20240115" 형식
        elif len(date_str) == 8 and date_str.isdigit():
            date_obj = datetime.strptime(date_str, "%Y%m%d")
        else:
            # 다른 형식 시도
            date_obj = datetime.strptime(date_str.split()[0], "%Y-%m-%d")
        
        return {
            "start": date_obj.strftime("%Y-%m-%d")
        }
    except:
        # 날짜 파싱 실패 시 None 반환
        return None


def save_to_notion(book_info: dict) -> bool:
    """
    도서 정보를 Notion 데이터베이스에 새 페이지로 생성합니다.
    
    Args:
        book_info: 도서 정보 딕셔너리
        
    Returns:
        성공 여부 (bool)
    """
    if not NOTION_API_KEY or not NOTION_DATABASE_ID:
        st.error("Notion API 키 또는 데이터베이스 ID가 설정되지 않았습니다.")
        return False
    
    try:
        notion = Client(auth=NOTION_API_KEY)
        
        # 데이터베이스 ID 정리 (URL에서 추출)
        clean_db_id = extract_notion_database_id(NOTION_DATABASE_ID)
        
        # 속성 매핑
        properties = {
            "제목": {
                "title": [
                    {
                        "text": {
                            "content": book_info.get("title", "제목 없음")
                        }
                    }
                ]
            }
        }
        
        # 저자 속성 (Text)
        if book_info.get("author"):
            properties["저자"] = {
                "rich_text": [
                    {
                        "text": {
                            "content": book_info.get("author", "")
                        }
                    }
                ]
            }
        
        # 출판사 속성 (Text)
        if book_info.get("publisher"):
            properties["출판사"] = {
                "rich_text": [
                    {
                        "text": {
                            "content": book_info.get("publisher", "")
                        }
                    }
                ]
            }
        
        # 출판일 속성 (Date)
        pub_date = format_pub_date(book_info.get("pub_date", ""))
        if pub_date:
            properties["출판일"] = {
                "date": pub_date
            }
        
        # ISBN 속성 (Text)
        isbn_value = book_info.get("isbn13") or book_info.get("isbn", "")
        if isbn_value:
            properties["ISBN"] = {
                "rich_text": [
                    {
                        "text": {
                            "content": isbn_value
                        }
                    }
                ]
            }
        
        # 표지 이미지 속성 (Files & media -> Embed link)
        cover_image = book_info.get("cover_image", "")
        if cover_image:
            properties["표지"] = {
                "files": [
                    {
                        "type": "external",
                        "name": "표지 이미지",
                        "external": {
                            "url": cover_image
                        }
                    }
                ]
            }
        
        # Notion 페이지 생성
        new_page = notion.pages.create(
            parent={"database_id": clean_db_id},
            properties=properties
        )
        
        # 설명이 있으면 페이지 내용에 추가
        if book_info.get("description"):
            notion.blocks.children.append(
                block_id=new_page["id"],
                children=[
                    {
                        "object": "block",
                        "type": "paragraph",
                        "paragraph": {
                            "rich_text": [
                                {
                                    "type": "text",
                                    "text": {
                                        "content": book_info.get("description", "")
                                    }
                                }
                            ]
                        }
                    }
                ]
            )
        
        return True
        
    except Exception as e:
        error_msg = str(e)
        st.error(f"Notion에 저장하는 중 오류가 발생했습니다: {error_msg}")
        
        # 자주 발생하는 오류에 대한 안내
        if "object_not_found" in error_msg.lower() or "database" in error_msg.lower():
            st.info("💡 **해결 방법:** Notion 데이터베이스 ID가 올바른지 확인하고, Integration이 데이터베이스에 연결되어 있는지 확인하세요.")
        elif "property" in error_msg.lower() or "schema" in error_msg.lower():
            st.info("💡 **해결 방법:** Notion 데이터베이스에 다음 속성들이 정확한 이름으로 존재하는지 확인하세요: 제목, 저자, 출판사, 출판일, ISBN, 표지")
        elif "unauthorized" in error_msg.lower() or "invalid" in error_msg.lower():
            st.info("💡 **해결 방법:** Notion API 키가 올바른지 확인하세요.")
        
        import traceback
        with st.expander("상세 오류 정보 보기"):
            st.code(traceback.format_exc())
        
        return False


def clean_isbn(isbn: str) -> str:
    """
    ISBN 문자열에서 하이픈과 공백을 제거합니다.
    
    Args:
        isbn: 원본 ISBN 문자열
        
    Returns:
        정리된 ISBN 문자열
    """
    if not isbn:
        return ""
    return re.sub(r'[-\s]', '', isbn.strip())


def extract_notion_database_id(db_id_or_url: str) -> str:
    """
    Notion 데이터베이스 ID를 URL에서 추출하거나 그대로 반환합니다.
    
    Args:
        db_id_or_url: Notion 데이터베이스 ID 또는 URL
        
    Returns:
        정리된 데이터베이스 ID
    """
    if not db_id_or_url:
        return ""
    
    db_id = db_id_or_url.strip()
    
    # URL 형식인 경우 ID 추출
    if "notion.site" in db_id or "notion.so" in db_id:
        # URL에서 마지막 경로 부분 추출
        match = re.search(r'([a-f0-9]{32}|[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12})', db_id)
        if match:
            db_id = match.group(1)
    
    # 하이픈 제거 (Notion API는 하이픈 유무 모두 허용하지만, 일관성을 위해 하이픈 제거)
    db_id = re.sub(r'-', '', db_id)
    
    return db_id


# ============================================================================
# Streamlit UI
# ============================================================================

def main():
    st.set_page_config(
        page_title="도서 정보 자동 입력",
        page_icon="📚",
        layout="centered"
    )
    
    st.title("📚 도서 정보 자동 입력 웹 앱")
    st.markdown("---")
    
    st.markdown("""
    이 앱은 ISBN 번호를 입력하면 알라딘 Open API에서 도서 정보를 가져와 
    Notion 데이터베이스에 자동으로 등록해줍니다.
    """)
    
    # ISBN 입력
    isbn_input = st.text_input(
        "ISBN 번호를 입력하세요",
        placeholder="예: 9788959897179 또는 978-89-5989-717-9",
        help="ISBN-10 또는 ISBN-13 형식으로 입력할 수 있습니다."
    )
    
    col1, col2 = st.columns([1, 4])
    
    with col1:
        submit_button = st.button("등록하기", type="primary", use_container_width=True)
    
    # 등록 버튼 클릭 시 처리
    if submit_button:
        if not isbn_input:
            st.warning("ISBN 번호를 입력해주세요.")
        else:
            # ISBN 정리
            cleaned_isbn = clean_isbn(isbn_input)
            
            if not cleaned_isbn:
                st.warning("올바른 ISBN 번호를 입력해주세요.")
            else:
                # 로딩 표시
                with st.spinner("도서 정보를 가져오는 중..."):
                    # 알라딘 API에서 도서 정보 가져오기
                    book_info = get_book_info(cleaned_isbn)
                
                if book_info:
                    # 도서 정보 확인 화면
                    st.markdown("---")
                    st.subheader("📖 도서 정보")
                    
                    col_img, col_info = st.columns([1, 2])
                    
                    with col_img:
                        if book_info.get("cover_image"):
                            st.image(book_info["cover_image"], use_container_width=True)
                    
                    with col_info:
                        st.markdown(f"### {book_info.get('title', '제목 없음')}")
                        if book_info.get("author"):
                            st.markdown(f"**저자:** {book_info.get('author')}")
                        if book_info.get("publisher"):
                            st.markdown(f"**출판사:** {book_info.get('publisher')}")
                        if book_info.get("pub_date"):
                            st.markdown(f"**출판일:** {book_info.get('pub_date')}")
                        if book_info.get("isbn13") or book_info.get("isbn"):
                            isbn_display = book_info.get("isbn13") or book_info.get("isbn")
                            st.markdown(f"**ISBN:** {isbn_display}")
                    
                    # Notion에 저장
                    st.markdown("---")
                    with st.spinner("Notion에 저장하는 중..."):
                        success = save_to_notion(book_info)
                    
                    if success:
                        st.success("✅ 도서 정보가 성공적으로 Notion에 등록되었습니다!")
                        if book_info.get("link"):
                            st.markdown(f"[알라딘에서 확인하기]({book_info.get('link')})")
                    else:
                        st.error("Notion에 저장하는 중 오류가 발생했습니다.")


if __name__ == "__main__":
    main()

