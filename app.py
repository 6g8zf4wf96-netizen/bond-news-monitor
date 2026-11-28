from datetime import datetime, timezone, timedelta
from decimal import Decimal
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
    "Минфин — аукционы ОФЗ": "https://minfin.gov.ru/ru/perfomance/public_debt/internal/operations/ofz/",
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
    "денежно-кредитной политик",
    "денежно-кредитная политик",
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


# Личные количества читаются только из Secrets.
st.divider()
st.subheader("Купоны — декабрь 2026")

st.warning(
    "Плановый календарь из рабочего справочника. "
    "Даты и суммы не сверены с официальными условиями выпусков. "
    "Это не подтверждение фактического зачисления."
)
st.caption(
    "Суммы до возможного налога. ОФЗ, амортизация и возврат "
    "номинала пока не включены. Выходные даты не переносились."
)

# Дата, название, ISIN, купон на одну облигацию.
# None означает неизвестную сумму, а не нулевую выплату.
december_coupons = [
    ("03.12.2026", "ВУШ 1Р4", "RU000A10BS76", "16.64"),
    ("10.12.2026", "СЕЛЛ-Сервис 1", "RU000A107GT6", "18.25"),
    ("11.12.2026", "Атомэнергопром 11", "RU000A10EJQ7", "36.65"),
    ("13.12.2026", "ТрансКонтейнер 2Р2", "RU000A10DG86", None),
    ("14.12.2026", "Атомэнергопром 17", "RU000A10FP91", None),
    ("15.12.2026", "Ростелеком Р23R", "RU000A10EBE0", "11.96"),
    ("17.12.2026", "РЖД 1Р-41R", "RU000A10B495", "42.76"),
    ("18.12.2026", "РЖД 1Р-38R", "RU000A10AZ60", "14.71"),
    ("19.12.2026", "РЖД 1Р-52R", "RU000A10EN11", "11.92"),
    ("19.12.2026", "АйДи Коллект 1Р5", "RU000A10BW88", "20.75"),
    ("21.12.2026", "Газпром капитал 3Р7", "RU000A10DLE1", "12.74"),
    ("22.12.2026", "Газпром нефть 5Р2R", "RU000A10DA66", None),
    ("27.12.2026", "ГПБ 001Р-21Р", "RU000A104B46", "81.47"),
    ("28.12.2026", "Газпром нефть 3Р15R", "RU000A10BK17", "1.64"),
    ("30.12.2026", "МТС 2Р-07", "RU000A10B1N3", "12.00"),
]


def format_rubles(value):
    return (
        f"{value:,.2f}".replace(",", " ").replace(".", ",")
        + " ₽"
    )


try:
    portfolio = st.secrets["portfolio"]
    quantities = {}

    for _, _, isin, _ in december_coupons:
        quantity = portfolio[isin]
        if type(quantity) is not int or quantity < 0:
            raise ValueError("Некорректное количество")
        quantities[isin] = quantity

except Exception:
    st.error(
        "Не удалось прочитать количества для календаря. "
        "Проверьте раздел [portfolio] в Secrets: "
        "для каждого выпуска нужно целое неотрицательное число. "
        "Содержимое Secrets не публикуйте."
    )

else:
    rows = []
    total = Decimal("0")
    unknown_count = 0

    for payment_date, name, isin, coupon in december_coupons:
        quantity = quantities[isin]

        if quantity == 0:
            continue

        if coupon is None:
            amount_text = "Неизвестно"
            unknown_count += 1
        else:
            amount = Decimal(coupon) * quantity
            total += amount
            amount_text = format_rubles(amount)

        rows.append({
            "Дата по справочнику": payment_date,
            "Выпуск": name,
            "Шт.": quantity,
            "Купон по позиции": amount_text,
        })

    if rows:
        st.dataframe(
            rows,
            hide_index=True,
            use_container_width=True,
        )
    else:
        st.info("Нет позиций с положительным количеством.")

    st.metric(
        "Итого известных корпоративных купонов",
        format_rubles(total),
    )
    st.caption(
        "До возможного налога; только строки с известной суммой."
    )

    if unknown_count:
        st.info(
            f"Выплат с неизвестной суммой: {unknown_count}. "
            "Они не включены в итог и не считаются нулевыми."
        )

    st.caption(
        "13 и 27 декабря — воскресенье; 19 декабря — суббота. "
        "Фактические сроки выплат требуют проверки условий выпусков."
    )
    st.divider()
st.subheader("ОФЗ — купоны декабря 2026")

st.caption(
    "Даты и купоны сообщены пользователем из карточек брокера. "
    "Официальная сверка пока не выполнена. "
    "Суммы до возможного налога, не подтверждение зачисления."
)

ofz_december = [
    ("02.12.2026", "26238", "35.40"),
    ("23.12.2026", "26250", "59.84"),
]

try:
    ofz_secrets = st.secrets["ofz_quantities"]
    ofz_rows = []
    ofz_total = Decimal("0")

    for payment_date, issue, coupon in ofz_december:
        quantity = ofz_secrets[issue]

        if type(quantity) is not int or quantity < 0:
            raise ValueError("Некорректное количество ОФЗ")

        if quantity == 0:
            continue

        amount = Decimal(coupon) * quantity
        ofz_total += amount

        ofz_rows.append({
            "Дата по карточке": payment_date,
            "Выпуск": f"ОФЗ {issue}",
            "Шт.": quantity,
            "Купон на облигацию": format_rubles(Decimal(coupon)),
            "Купон по позиции": format_rubles(amount),
        })

except Exception:
    st.error(
        "Не удалось прочитать количества ОФЗ. "
        "Проверьте раздел [ofz_quantities] в Secrets: "
        "нужны номера 26238 и 26250 и целые "
        "неотрицательные количества. "
        "Содержимое Secrets не публикуйте."
    )

else:
    if ofz_rows:
        st.dataframe(
            ofz_rows,
            hide_index=True,
            use_container_width=True,
        )
    else:
        st.info("Нет позиций ОФЗ с положительным количеством.")

    st.metric(
        "Известные купоны ОФЗ за декабрь",
        format_rubles(ofz_total),
    )

    # Пересчитываем корпоративную часть из Secrets,
    # не записывая личные количества в публичный код.
    try:
        corporate_total = Decimal("0")
        corporate_secrets = st.secrets["portfolio"]

        for _, _, isin, coupon in december_coupons:
            quantity = corporate_secrets[isin]

            if type(quantity) is not int or quantity < 0:
                raise ValueError("Некорректное количество")

            if coupon is not None:
                corporate_total += Decimal(coupon) * quantity

    except Exception:
        st.warning(
            "Общий итог не рассчитан: "
            "не удалось прочитать корпоративные позиции."
        )

    else:
        st.metric(
            "Всего известных купонов — декабрь 2026",
            format_rubles(corporate_total + ofz_total),
        )
        st.caption(
            "Корпоративные облигации + две выплаты ОФЗ. "
            "Три корпоративных купона с неизвестной суммой, "
            "амортизация и возврат номинала не включены. "
            "Налог не вычитался."
        )
            
