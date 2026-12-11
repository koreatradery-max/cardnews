"""텔레그램 안내에 붙일 추천 노래 (실제 있는 곡만 직접 골라 둔 목록, 가사는 넣지 않음). 소식 분위기에 맞춰 고른다."""
import urllib.parse

SONGS = {
    "따뜻": ["아이유 - 마음", "폴킴 - 모든 날, 모든 순간", "성시경 - 너의 모든 순간", "적재 - 별 보러 가자",
            "김동률 - 감사", "AKMU - 오랜 날 오랜 밤", "이적 - 달팽이", "멜로망스 - 선물",
            "10CM - 그라데이션", "옥상달빛 - 수고했어, 오늘도"],
    "뭉클": ["전인권 - 걱정말아요 그대", "김광석 - 바람이 불어오는 곳", "박효신 - 야생화", "이하이 - 한숨",
            "아이유 - 무릎", "god - 길", "YB - 흰수염고래", "임재범 - 비상", "이소라 - 바람이 분다",
            "자우림 - 스물다섯, 스물하나"],
    "밝음": ["DAY6 - 한 페이지가 될 수 있게", "볼빨간사춘기 - 여행", "아이유 - 좋은 날", "AKMU - 200%",
            "잔나비 - 주저하는 연인들을 위해", "크러쉬 - Beautiful", "Bruno Mars - Count on Me",
            "Pharrell Williams - Happy", "Jason Mraz - I'm Yours", "DAY6 - 행복했던 날들이었다"],
    "잔잔": ["아이유 - 밤편지", "김광석 - 서른 즈음에", "정승환 - 눈사람", "폴킴 - 비", "권진아 - 운이 좋았지",
            "검정치마 - Everything", "백예린 - Square (2017)", "이문세 - 옛사랑", "선우정아 - 도망가자",
            "Coldplay - Fix You"],
}


def pick(mood, history, rnd):
    pool = SONGS.get(mood) or SONGS["따뜻"]
    recent = {h.get("song") for h in history[-20:]}
    fresh = [s for s in pool if s not in recent] or pool
    return rnd.choice(fresh)


def link(song):
    return "https://www.youtube.com/results?search_query=" + urllib.parse.quote(song)
