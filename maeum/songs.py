"""텔레그램 시안에 붙일 추천 노래. 실제로 있는 곡만 직접 골라둔 목록에서 시간대에 맞게 고른다 (가사는 넣지 않음)."""
import urllib.parse

SONGS = {
    "아침": [
        "적재 - 별 보러 가자", "볼빨간사춘기 - 여행", "DAY6 - 한 페이지가 될 수 있게", "아이유 - 좋은 날",
        "폴킴 - 모든 날, 모든 순간", "잔나비 - 주저하는 연인들을 위해", "백예린 - Square (2017)",
        "AKMU - 200%", "10CM - 폰서트", "크러쉬 - Beautiful",
    ],
    "점심": [
        "전인권 - 걱정말아요 그대", "옥상달빛 - 수고했어, 오늘도", "성시경 - 너의 모든 순간", "폴킴 - 너를 만나",
        "AKMU - 오랜 날 오랜 밤", "오혁 - 소녀", "에일리 - 첫눈처럼 너에게 가겠다", "적재 - 나랑 같이 걸을래",
        "DAY6 - 예뻤어", "아이유 - 너랑 나",
    ],
    "저녁": [
        "아이유 - 밤편지", "아이유 - 무릎", "김광석 - 서른 즈음에", "이하이 - 한숨", "박효신 - 야생화",
        "이소라 - 바람이 분다", "정승환 - 눈사람", "한동근 - 그대라는 사치", "옥상달빛 - 수고했어, 오늘도",
        "전인권 - 걱정말아요 그대", "성시경 - 두 사람", "폴킴 - 비",
    ],
}


def pick(slot, history, rnd):
    pool = SONGS.get(slot, SONGS["저녁"])
    recent = {h.get("song") for h in history[-12:]}
    fresh = [s for s in pool if s not in recent] or pool
    return rnd.choice(fresh)


def link(song):
    return "https://www.youtube.com/results?search_query=" + urllib.parse.quote(song)
