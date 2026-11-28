
from datetime import datetime, timezone, timedelta
from html import unescape
import re

import feedparser
import requests
import certifi
import streamlit as st

st.set_page_config(
    page_title="Монитор облигаций",
    page_icon="📊",
    layout="centered",
)

st.title("📊 Монитор облигаций")
st.caption("ЦБ → облигации → остальное. Только нужные источники.")

st.subheader("Официальные источники")

sources = {
    "ЦБ — ставка, ожидания, выступления": "https://www.cbr.ru/",
    "Росстат — инфляция": "https://rosstat.gov.ru/",
    "Минфин — аукционы ОФЗ": "https://minfin.gov.ru/",
    "Мосбиржа — облигации": "https://www.moex.com/",
    "НРД — информация о выплатах": "https://www.nsd.ru/",
    "Раскрытие информации эмитентов": "https://www.e-disclosure.ru/",
}

for name, url in sources.items():
    st.link_button(name, url, use_container_width=True)

st.divider()
st.subheader("П1 / П2 — публикации Банка России")

st.info(
    "Пока автоматически загружается только лента ЦБ. "
    "Отбор по словам может пропустить важную публикацию. "
    "Проверяйте полный текст по ссылке."
)

keywords = (
    "ключевая ставка",
    "ключевой ставки",
    "ключевую ставку",
    "инфляц",
    "набиуллин",
    "заботкин",
    "денежно-кредитной политик", "денежно-кредитная политик",
    "инфляционные ожидания",
    "инфляционных ожиданий",
    "ценовые ожидания",
    "ценовых ожиданий",
    "резюме обсуждения",
)

only_relevant = st.checkbox(
    "Только публикации по ключевым словам",
    value=True,
)


@st.cache_data(ttl=900, show_spinner=False)
def load_news():
    response = requests.get(
        "https://www.cbr.ru/rss/RssNews",
        timeout=25,
        headers={"User-Agent": "BondNewsMonitor/1.0"},
    )
    response.raise_for_status()
    feed = feedparser.parse(response.content)

    if not feed.entries:
        raise ValueError("Лента не содержит доступных записей.")

    loaded_at = datetime.now(timezone.utc).strftime(
        "%d.%m.%Y %H:%M UTC"
    )
    return feed.entries, loaded_at


if st.button("🔄 Обновить новости", use_container_width=True):
    load_news.clear()

try:
    with st.spinner("Загружаем ленту ЦБ…"):
        entries, loaded_at = load_news()

    st.caption(f"Успешная загрузка: {loaded_at}")
    shown = 0
    period = st.selectbox(
        "Период публикаций",
        ["За 7 дней", "Сегодня", "Вся доступная лента"],
    )
    msk = timezone(timedelta(hours=3))
    today = datetime.now(msk).date()
    for entry in entries:
        published = entry.get("published_parsed")
        if period != "Вся доступная лента":
            if not published:
                continue
            published_date = datetime(
                *published[:6], tzinfo=timezone.utc
            ).astimezone(msk).date()
            start_date = (
                today
                if period == "Сегодня"
                else today - timedelta(days=6)
            )
            if not start_date <= published_date <= today:
                continue
        title = entry.get("title", "Без заголовка")
        summary = unescape(
            re.sub("<[^>]+>", " ", entry.get("summary", ""))
        )
        summary = " ".join(summary.split())
        text = f"{title} {summary}".lower()

        if only_relevant and not any(
            word in text for word in keywords
        ):
            continue

        st.markdown(f"### {title}")
        st.caption(entry.get("published", "Дата не указана"))

        if summary:
            st.write(summary[:600])

        link = entry.get("link", "")
        if link.startswith("https://"):
            st.link_button("Открыть первоисточник", link)

        st.divider()
        shown += 1

        if shown >= 25:
            break

    if not shown:
        st.warning(
            "В загруженной части ленты совпадений нет. "
            "Это не означает отсутствия важных событий. "
            "Отключите фильтр или откройте сайт ЦБ."
        )

except Exception as error:
    st.error(
        "Не удалось загрузить ленту ЦБ. "
        "Это не означает, что новостей нет."
    )
    with st.expander("Техническая информация"):
        st.code(str(error))

st.caption("Данные из открытых источников. Не торговая рекомендация.")
st.divider()
st.subheader("П1 — инфляция Росстата")

st.link_button(
    "Открыть раздел «Цены» Росстата",
    "https://rosstat.gov.ru/statistics/price",
    use_container_width=True,
)

if st.button("Проверить подключение к Росстату"):
    try:
        with st.spinner("Проверяем доступ…"):
            response = requests.get(
                "https://rosstat.gov.ru/statistics/price",
                timeout=30,
                verify=certifi.where(),
                headers={"User-Agent": "BondNewsMonitor/1.0"},
            )
            response.raise_for_status()

        page = response.text.lower()
        if "росстат" in page and "цен" in page:
            st.success(
                "Страница доступна. Можно переходить "
                "к настройке сбора публикаций."
            )
        else:
            st.warning(
                "Ответ получен, но содержимое страницы "
                "нужно проверить. Сбор ещё не подключён."
            )

        st.caption(f"Код ответа: {response.status_code}")

    except requests.RequestException as error:
        st.error(
            "Сервер приложения не смог получить страницу. "
            "Это не означает отсутствия новых данных."
        )
        with st.expander("Техническая информация"):
            st.code(str(error))
