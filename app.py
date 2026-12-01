from datetime import datetime, timezone, timedelta
from decimal import Decimal
from html import unescape
import re

import certifi
import feedparser
import requests
import streamlit as st


st.set_page_config(
    page_title="Монитор облигаций",
    page_icon="📊",
    layout="centered",
)

MSK = timezone(timedelta(hours=3))
today = datetime.now(MSK).date()

st.title("📊 Монитор облигаций")
st.caption("ЦБ → облигации → остальное. Только нужные источники.")

st.subheader("Официальные источники")

sources = {
    "ЦБ — ставка, ожидания, выступления": "https://www.cbr.ru/",
    "Росстат — инфляция": "https://rosstat.gov.ru/",
    "Минфин — аукционы ОФЗ": (
        "https://minfin.gov.ru/ru/perfomance/"
        "public_debt/internal/operations/ofz/"
    ),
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

    loaded_at = datetime.now(MSK).strftime(
        "%d.%m.%Y %H:%M МСК"
    )
    return feed.entries, loaded_at


if st.button("🔄 Обновить новости", use_container_width=True):
    load_news.clear()

try:
    with st.spinner("Загружаем ленту ЦБ…"):
        entries, loaded_at = load_news()

    st.caption(f"Успешная загрузка: {loaded_at}")

    period = st.selectbox(
        "Период публикаций",
        ["За 7 дней", "Сегодня", "Вся доступная лента"],
    )
    shown = 0

    for entry in entries:
        published = entry.get("published_parsed")

        if period != "Вся доступная лента":
            if not published:
                continue

            published_date = datetime(
                *published[:6], tzinfo=timezone.utc
            ).astimezone(MSK).date()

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


# Личные количества в коде отсутствуют.
# Все количества читаются из Streamlit Secrets.

def format_rubles(value):
    return (
        f"{value:,.2f}".replace(",", " ").replace(".", ",")
        + " ₽"
    )


def read_quantity(section, key):
    value = st.secrets[section][key]
    if type(value) is not int or value < 0:
        raise ValueError("Нужно целое неотрицательное количество")
    return value


# Номер, раздел Secrets, ключ, дата по карточке, купон.
# Для 29029 сохранена существующая структура Secrets.
ofz_reference = [
    ("29029", "portfolio", "RU000A10D525", "22.01.2027", None),
    ("26230", "ofz_quantities", "26230", "31.03.2027", "38.39"),
    ("26238", "ofz_quantities", "26238", "02.12.2026", "35.40"),
    ("26254", "ofz_quantities", "26254", "21.04.2027", "64.82"),
    ("26250", "ofz_quantities", "26250", "23.12.2026", "59.84"),
]

st.divider()
st.subheader("Все ОФЗ портфеля")

st.caption(
    "Девять выпусков независимо от выбранного месяца. "
    "Показана одна внесённая дата для каждого выпуска, "
    "а не полный график купонов. Источник — карточки брокера "
    "со слов пользователя. Официальная сверка не выполнена."
)

ofz_rows = []
ofz_missing = []

ofz_display_reference = ofz_reference + [
    ("26218", "ofz_quantities", "26218", "24.03.2027", "42.38"),
    ("26221", "ofz_quantities", "26221", "31.03.2027", "38.39"),
    ("46020", "ofz_quantities", "46020", "10.02.2027", "34.41"),
    ("26247", "ofz_quantities", "26247", "26.05.2027", "61.08"),
]

for issue, section, key, date_text, coupon in ofz_display_reference:
    try:
        quantity = read_quantity(section, key)
    except Exception:
        ofz_missing.append(issue)
        continue

    amount_text = "Неизвестно"
    coupon_text = "Неизвестно"

    if coupon is not None:
        coupon_value = Decimal(coupon)
        coupon_text = format_rubles(coupon_value)
        amount_text = format_rubles(coupon_value * quantity)

    ofz_rows.append({
        "Выпуск": f"ОФЗ {issue}",
        "Шт.": quantity,
        "Внесённая дата": date_text,
        "Купон на облигацию": coupon_text,
        "Купон по позиции": amount_text,
    })

if ofz_rows:
    st.dataframe(
        ofz_rows,
        hide_index=True,
        use_container_width=True,
    )

if ofz_missing:
    st.error(
        "Не удалось прочитать количества ОФЗ: "
        + ", ".join(ofz_missing)
        + ". Проверьте Secrets, не публикуя их содержимое."
    )


# Дата, название, ключ Secrets, купон на одну облигацию.
# None — неизвестная сумма, не подтверждённый нулевой купон.
corporate_events = [
    ("30.11.2026", "МТС 2Р-07", "RU000A10B1N3", "12.00"),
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
    ("02.01.2027", "ВУШ 1Р4", "RU000A10BS76", "16.64"),
    ("09.01.2027", "СЕЛЛ-Сервис 1", "RU000A107GT6", "16.77"),
    ("13.01.2027", "РОСЭКСИМБАНК 2Р5", "RU000A108ZT4", None),
    ("17.01.2027", "РЖД 1Р-38R", "RU000A10AZ60", "14.71"),
    ("18.01.2027", "РЖД 1Р-52R", "RU000A10EN11", "11.92"),
    ("18.01.2027", "АйДи Коллект 1Р5", "RU000A10BW88", "20.75"),
    ("29.01.2027", "МТС 2Р-07", "RU000A10B1N3", "12.00"),
    ("01.02.2027", "ВУШ 1Р4", "RU000A10BS76", "16.64"),
    ("16.02.2027", "РЖД 1Р-38R", "RU000A10AZ60", "14.71"),
    ("17.02.2027", "РЖД 1Р-52R", "RU000A10EN11", "11.92"),
    ("17.02.2027", "АйДи Коллект 1Р5", "RU000A10BW88", "20.75"),
    ("17.02.2027", "Эталон Фин1", "RU000A105VU7", "52.36"),
    ("28.02.2027", "МТС 2Р-07", "RU000A10B1N3", "12.00"),
    ("03.03.2027", "ВУШ 1Р4", "RU000A10BS76", "16.64"),
    ("12.03.2027", "Атомэнергопром 11", "RU000A10EJQ7", "36.65"),
    ("18.03.2027", "РЖД 1Р-38R", "RU000A10AZ60", "14.71"),
    ("18.03.2027", "РЖД 1Р-41R", "RU000A10B495", "42.76"),
    ("19.03.2027", "РЖД 1Р-52R", "RU000A10EN11", "11.92"),
    ("19.03.2027", "АйДи Коллект 1Р5", "RU000A10BW88", "20.75"),
    ("02.04.2027", "ВУШ 1Р4", "RU000A10BS76", "16.64"),
    ("17.04.2027", "РЖД 1Р-38R", "RU000A10AZ60", "14.71"),
    ("18.04.2027", "РЖД 1Р-52R", "RU000A10EN11", "11.92"),
    ("18.04.2027", "АйДи Коллект 1Р5", "RU000A10BW88", "20.75"),
]

events = []

for date_text, name, key, coupon in corporate_events:
    events.append({
        "date": datetime.strptime(date_text, "%d.%m.%Y").date(),
        "name": name,
        "section": "portfolio",
        "key": key,
        "coupon": coupon,
        "kind": "Корпоративные",
    })

for issue, section, key, date_text, coupon in ofz_reference:
    events.append({
        "date": datetime.strptime(date_text, "%d.%m.%Y").date(),
        "name": f"ОФЗ {issue}",
        "section": section,
        "key": key,
        "coupon": coupon,
        "kind": "ОФЗ",
    })

# Дополнительные купоны ОФЗ из карточек брокера.
# Официальная сверка пока не выполнена.
extra_ofz_coupons = [
    ("24.03.2027", "26218", "42.38"),
    ("22.09.2027", "26218", "42.38"),
    ("31.03.2027", "26221", "38.39"),
    ("29.09.2027", "26221", "38.39"),
    ("10.02.2027", "46020", "34.41"),
    ("11.08.2027", "46020", "34.41"),
    ("26.05.2027", "26247", "61.08"),
    ("24.11.2027", "26247", "61.08"),
]

for date_text, issue, coupon in extra_ofz_coupons:
    events.append({
        "date": datetime.strptime(date_text, "%d.%m.%Y").date(),
        "name": f"ОФЗ {issue}",
        "section": "ofz_quantities",
        "key": issue,
        "coupon": coupon,
        "kind": "ОФЗ",
    })

events.sort(key=lambda item: (item["date"], item["name"]))

st.divider()
st.subheader("Календарь купонов — выбор месяца")

st.warning(
    "Неполный плановый календарь из карточек брокера "
    "и рабочего справочника. Даты и суммы официально не сверены. "
    "Автоматическое обновление графиков не подключено. "
    "Отсутствие строки не означает отсутствия выплаты."
)

st.caption(
    "Суммы до возможного налога. Амортизация и возврат номинала "
    "не включены. Выходные даты автоматически не переносились. "
    "Плановая дата не подтверждает фактическое зачисление."
)

month_names = [
    "Январь", "Февраль", "Март", "Апрель",
    "Май", "Июнь", "Июль", "Август",
    "Сентябрь", "Октябрь", "Ноябрь", "Декабрь",
]

current_month = (today.year, today.month)
months = {
    (event["date"].year, event["date"].month)
    for event in events
}
months.add(current_month)
months = sorted(months)

selected_month = st.selectbox(
    "Месяц выплат",
    options=months,
    index=months.index(current_month),
    format_func=lambda item: (
        f"{month_names[item[1] - 1]} {item[0]}"
    ),
)

selected_events = [
    event for event in events
    if (event["date"].year, event["date"].month) == selected_month
]

rows = []
missing_names = []
unknown_count = 0
totals = {
    "Корпоративные": Decimal("0"),
    "ОФЗ": Decimal("0"),
}

for event in selected_events:
    try:
        quantity = read_quantity(event["section"], event["key"])
    except Exception:
        missing_names.append(event["name"])
        continue

    if quantity == 0:
        continue

    if event["coupon"] is None:
        coupon_text = "Неизвестно"
        amount_text = "Неизвестно"
        unknown_count += 1
    else:
        coupon = Decimal(event["coupon"])
        amount = coupon * quantity
        totals[event["kind"]] += amount
        coupon_text = format_rubles(coupon)
        amount_text = format_rubles(amount)

    rows.append({
        "Плановая дата": event["date"].strftime("%d.%m.%Y"),
        "Выпуск": event["name"],
        "Шт. сейчас": quantity,
        "Купон на облигацию": coupon_text,
        "Купон по позиции": amount_text,
    })

if rows:
    st.dataframe(
        rows,
        hide_index=True,
        use_container_width=True,
    )

    if missing_names:
        st.warning(
            "Итог ниже частичный: некоторые количества "
            "не удалось прочитать."
        )

    st.metric(
        "Известные корпоративные купоны",
        format_rubles(totals["Корпоративные"]),
    )
    st.metric(
        "Известные купоны ОФЗ",
        format_rubles(totals["ОФЗ"]),
    )
    st.metric(
        "Всего известных купонов за выбранный месяц",
        format_rubles(sum(totals.values(), Decimal("0"))),
    )

    if unknown_count:
        st.info(
            f"Выплат с неизвестной суммой: {unknown_count}. "
            "Они не включены в итог и не считаются нулевыми."
        )

elif not selected_events:
    st.info(
        "В календаре нет данных за выбранный месяц. "
        "Это не означает отсутствия выплат."
    )

elif not missing_names:
    st.info(
        "Для внесённых на этот месяц выплат "
        "нет позиций с положительным количеством."
    )

if missing_names:
    st.error(
        "Не удалось прочитать количества: "
        + ", ".join(sorted(set(missing_names)))
        + ". Проверьте Secrets. Их содержимое не публикуйте."
    )

st.caption(
    "Расчёт использует текущие количества из Secrets для всех дат. "
    "История сделок и право на конкретный купон не учитываются. "
    "После изменения количества пересчитаются и прошлые месяцы. "
    "Календарь не является реестром фактических поступлений."
)
st.divider()
st.subheader("Весь портфель — ОФЗ и корпоративные облигации")

st.caption(
    "Текущие количества из Secrets, независимо от месяца календаря. "
    "Справочник выпусков из переписки; официальная сверка "
    "идентификаторов пока не выполнена."
)

corporate_reference = [
    ("Газпром нефть 005Р-12", "RU000A10G5K5"),
    ("ГПБ 001Р-21Р", "RU000A104B46"),
    ("РЖД 1Р-38R", "RU000A10AZ60"),
    ("РЖД 1Р-52R", "RU000A10EN11"),
    ("РЖД БО1Р1R", "RU000A0JXN05"),
    ("РЖД 1Р-41R", "RU000A10B495"),
    ("Атомэнергопром 17", "RU000A10FP91"),
    ("Атомэнергопром 11", "RU000A10EJQ7"),
    ("Газпром капитал 3Р7", "RU000A10DLE1"),
    ("АйДи Коллект 1Р5", "RU000A10BW88"),
    ("Газпром нефть 3Р15R", "RU000A10BK17"),
    ("Газпром нефть 5Р2R", "RU000A10DA66"),
    ("ТрансКонтейнер 2Р2", "RU000A10DG86"),
    ("РОСЭКСИМБАНК 2Р5", "RU000A108ZT4"),
    ("МТС 2Р-07", "RU000A10B1N3"),
    ("Ростелеком Р23R", "RU000A10EBE0"),
    ("Эталон Фин1", "RU000A105VU7"),
    ("СЕЛЛ-Сервис 1", "RU000A107GT6"),
    ("Нафтатранс плюс БО4", "RU000A105CF8"),
    ("ВУШ 1Р4", "RU000A10BS76"),
]

all_portfolio_rows = []
portfolio_read_errors = []

additional_ofz = [
    ("26218", "ofz_quantities", "26218", None, None),
    ("26221", "ofz_quantities", "26221", None, None),
    ("46020", "ofz_quantities", "46020", None, None),
    ("26247", "ofz_quantities", "26247", None, None),
]

for issue, section, key, _, _ in ofz_reference + additional_ofz:
    name = f"ОФЗ {issue}"

    try:
        quantity = read_quantity(section, key)
    except Exception:
        portfolio_read_errors.append(name)
        continue

    if quantity > 0:
        all_portfolio_rows.append({
            "Тип": "ОФЗ",
            "Выпуск": name,
            "ISIN / номер выпуска": issue,
            "Количество, шт.": quantity,
            "Примечание": "",
        })

for name, isin in corporate_reference:
    try:
        quantity = read_quantity("portfolio", isin)
    except Exception:
        portfolio_read_errors.append(name)
        continue

    if quantity > 0:
        note = ""
        if isin == "RU000A105CF8":
            note = (
                "Статус обязательств не установлен; "
                "будущие поступления не заложены"
            )

        all_portfolio_rows.append({
            "Тип": "Корпоративные",
            "Выпуск": name,
            "ISIN / номер выпуска": isin,
            "Количество, шт.": quantity,
            "Примечание": note,
        })

if all_portfolio_rows:
    st.dataframe(
        all_portfolio_rows,
        hide_index=True,
        use_container_width=True,
    )

    ofz_count = sum(
        row["Тип"] == "ОФЗ"
        for row in all_portfolio_rows
    )
    corporate_count = sum(
        row["Тип"] == "Корпоративные"
        for row in all_portfolio_rows
    )

    st.caption(
        f"Выпусков в таблице: {len(all_portfolio_rows)}. "
        f"ОФЗ: {ofz_count}; корпоративных: {corporate_count}."
    )
else:
    st.info("Нет прочитанных позиций с положительным количеством.")

if portfolio_read_errors:
    st.error(
        "Не удалось прочитать количества: "
        + ", ".join(portfolio_read_errors)
        + ". Проверьте Secrets, не публикуя их содержимое."
    )
st.divider()
st.subheader("Архив документов — проверка подключения")

if st.button("Проверить доступ к архиву"):
    try:
        import boto3
        from botocore.config import Config

        settings = st.secrets["yandex_storage"]

        storage = boto3.client(
            "s3",
            endpoint_url=settings["endpoint_url"],
            aws_access_key_id=settings["access_key_id"],
            aws_secret_access_key=settings["secret_access_key"],
            region_name="ru-central1",
            config=Config(
                signature_version="s3v4",
                connect_timeout=10,
                read_timeout=20,
                retries={"max_attempts": 2},
            ),
        )

        storage.list_objects_v2(
            Bucket=settings["bucket"],
            MaxKeys=1,
        )

        st.success(
            "Доступ к списку файлов работает. "
            "Загрузка и скачивание пока не проверены."
        )

    except Exception:
        st.error(
            "Подключение не удалось. Проверьте настройки "
            "Secrets и права сервисного аккаунта. "
            "Ключи не публикуйте."
        )
