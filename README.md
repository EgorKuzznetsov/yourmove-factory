# 🎬 YOUR MOVE: автономная фабрика YouTube Shorts

Каждый день в **11:30 и 17:30 по Берлину** фабрика сама берёт следующий сценарий, **озвучивает его нейронным голосом**, рисует 2D-ролик «What would you choose?» (1080×1920, 40–55 с) с субтитрами по словам, публикует в **YouTube Shorts** и присылает тебе копию в Telegram (для TikTok). Компьютер не нужен, всё настраивается с iPhone.

```
GitHub Actions (бесплатно)
 1. следующий сценарий из stories/stories.json
 2. озвучка: голоса Microsoft Edge (edge-tts), тайминг каждого слова
 3. рендер: фон-локация, персонажи, субтитры, экран выбора A/B, таймер, звуки
 4. YouTube Data API → Shorts      5. Telegram → копия + подпись для TikTok
 6. когда в очереди < 6 сценариев: Gemini сам пишет 10 новых и ставит в очередь
```

## Формат Shorts: «What would it feel like…?» (неон)

С 2 декабря Shorts выходят в неоновом стиле: реальное историческое событие от второго лица, чёрный фон, красный неон, рентгеновские фигуры, крупные слова сверху (ключевые красным), карточки с цифрами, таймеры, штампы, молнии. Сценарии пишет Gemini (`stories/feel.json`), каждый новый приходит в Telegram — ответь «-», чтобы убрать. Тема сейчас: тёмная история, исторические пытки и наказания (`config.json` → `"feelTheme": "dark"`), без описания ран, иначе YouTube ограничит показы. Альтернатива: `"survival"` (космос, море, горы, спасения; архив таких историй в `stories/feel_archive.json`). Ролик начинается с самого напряжённого момента, потом карточка «год и место». Вернуть старый формат с выбором A/B: `config.json` → `"format": "choice"`.

## Длинные истории (раз в неделю)

Каждое **воскресенье в 14:00** Gemini пишет «what if» историю на 11–12 минут в неоновом стиле («What would it feel like to be the last person on Earth / survive an apocalypse / wake up in 3026…»), фабрика озвучивает её и собирает горизонтальное видео 1920×1080: неоновый зал, рентген-фигуры, карточки, таймеры, крупные слова сверху, главы. Старый спокойный стиль: `config.json` → `longform.style: "classic"`. На YouTube уходит обычным видео с главами в описании и своей обложкой; в Telegram приходит обложка, ссылка и лёгкая копия. Длинные видео дают watch time для монетизации и платят в десятки раз больше Shorts.

Вручную: **Actions → longform → Run workflow** (`preview` = только в Telegram, `produce` = на YouTube). День/время: `config.json` → `longform`.

## Сводка в Telegram (понедельник, 9:00)

Подписчики и просмотры с приростом за неделю, Shorts против длинных, лучшие и слабые ролики недели, какие темы заходят, путь к монетизации. Вручную: **Actions → stats → Run workflow**.

Удержание (% досмотра) и часы просмотра: включи **YouTube Analytics API** в Google Cloud и получи новый refresh token в OAuth Playground с тремя scope: `youtube.upload youtube.readonly yt-analytics.readonly` → обнови секрет `YT_REFRESH_TOKEN`.

## Что внутри

| | |
|---|---|
| **14 сценариев** | готовы в `stories/stories.json`, хватит на неделю (2 ролика в день) |
| **Озвучка** | бесплатно, ключ не нужен. Голос задаётся в `config.json` (`voice`), если он недоступен, фабрика берёт запасной |
| **12 локаций** | night, elevator, white, cafe, train, room, house, office, park, classroom, mirror, space |
| **Структура ролика** | крючок → завязка → экран A/B с таймером → исход A → исход B (поворот со вспышкой) → «Comment A or B» |
| **Звук** | голос + синтезированные эффекты (вжух, pop, тиканье таймера, сердцебиение) + тихий фон, эффекты приглушаются под голосом |
| **Новые сценарии** | Gemini сам дописывает очередь (`autoApprove`), каждый новый сценарий приходит в Telegram: ответь «-», чтобы убрать |
| **Метаданные** | заголовок, описание с вариантами A/B, ровно 5 хештегов, без длинных тире |

## Сколько стоит: 0 €

GitHub Actions: ~3 мин на ролик + короткие проверки ответов в Telegram ≈ 350 мин/мес из 2000 бесплатных. Озвучка, YouTube API, Telegram, Gemini: бесплатно.

---

# Установка с iPhone (≈30 минут, один раз)

## Шаг 1. Репозиторий

1. github.com → **+ → New repository** → имя `yourmove-factory` → **Private** → отметь **Add a README** → **Create**.
2. Нужен токен с правом менять workflows. Можно создать новый: **Settings → Developer settings → Personal access tokens → Fine-grained tokens → Generate new token** → доступ только к `yourmove-factory`, права **Actions, Contents, Workflows: Read and write**.
3. В репозитории: **Settings → Secrets and variables → Actions → New repository secret** → `GH_PAT` = токен.
4. **Add file → Upload files** → `yourmove-factory.zip` → **Commit changes**.
5. **Add file → Create new file** → имя `.github/workflows/unpack.yml` → вставь содержимое `unpack.yml` → **Commit**.
6. Вкладка **Actions** → через ~30 с «unpack» распакует проект и удалит себя. Обнови страницу: должны появиться папки `factory`, `stories`, `fonts`.

## Шаг 2. Telegram (5 минут)

1. **@BotFather** → `/newbot` → например `yourmove_factory_bot`. Скопируй токен. **Нужен новый бот**, не @station_deutsch_bot и не бот старой фабрики: этот бот читает твои ответы «+».
2. Напиши новому боту `/start`.
3. В Safari открой `https://api.telegram.org/bot<ТОКЕН>/getUpdates` → найди `"chat":{"id":123456789` → это chat id.
4. GitHub Secrets: `TG_BOT_TOKEN`, `TG_CHAT_ID`.

**Тест озвучки и картинки:** Actions → **produce** → **Run workflow** → mode: `preview` → **Run**. Через 2–3 минуты в Telegram придёт ролик «The Envelope». На YouTube ничего не уходит. Послушай голос: если не нравится, поменяй `voice` в `config.json` (варианты ниже).

## Шаг 3. YouTube-канал YOUR MOVE

Создай бренд-канал: youtube.com/channel_switcher → «Создать канал» (в Safari включи «Настольный сайт»). В YouTube Studio → **Настройки → Канал → Расширенные** укажи «Не для детей».

## Шаг 4. Подключить YouTube к фабрике (10 минут)

Используем тот же Google Cloud-проект, что у Station Deutsch.

1. console.cloud.google.com → проект `station-factory` → **APIs & Services → Credentials** → открой свой **OAuth 2.0 Client ID** (Web application).
2. В **Authorized redirect URIs** добавь `https://developers.google.com/oauthplayground` → **Save**.
3. Открой **developers.google.com/oauthplayground** → ⚙️ (справа сверху) → отметь **Use your own OAuth credentials** → вставь Client ID и Client secret.
4. Слева в поле «Input your own scopes» вставь:
   `https://www.googleapis.com/auth/youtube.upload https://www.googleapis.com/auth/youtube.readonly`
   → **Authorize APIs** → выбери свой Google-аккаунт → **выбери канал YOUR MOVE** (не Station Deutsch!) → «Дополнительно → Перейти» → **Разрешить**.
5. **Step 2 → Exchange authorization code for tokens** → скопируй **Refresh token**.
6. GitHub Secrets: `YT_CLIENT_ID`, `YT_CLIENT_SECRET` (те же, что в шаге 3), `YT_REFRESH_TOKEN`.

Готово: завтра в 18:00 выйдет первый Shorts. Хочешь сразу: Actions → produce → Run workflow (mode `publish`).

> Если приложение в Google Cloud всё ещё в режиме *Testing*, токен умрёт через 7 дней. Проверь: **OAuth consent screen → Audience → In production**.

## Шаг 5. Автогенерация сценариев (Gemini)

aistudio.google.com → **Get API key** → GitHub Secret `GEMINI_API_KEY`. Когда в очереди остаётся меньше 6 сценариев, фабрика сама просит Gemini написать 10 новых и ставит их в очередь. Каждый новый сценарий приходит тебе в Telegram. **Ответь на сообщение**:

- `-` → убрать из очереди (если ещё не опубликован)
- `end: Would you stay?` → исправить поле

Хочешь одобрять вручную: в `config.json` поставь `"autoApprove": false`, тогда сценарии попадают в очередь только после твоего `+`.

---

## Управление

| Что | Как |
|---|---|
| Опубликовать вне расписания | Actions → produce → Run workflow |
| Конкретный сценарий | Run workflow → story: `s07` |
| Только посмотреть ролик | Run workflow → mode: `preview` |
| Свой сценарий | добавь объект в `stories/stories.json` (поля как у остальных) |
| Голос | `config.json` → `voice`: `en-US-AndrewNeural` (по умолч.), `en-US-ChristopherNeural`, `en-US-GuyNeural`, `en-US-BrianNeural`, женские: `en-US-AvaNeural`, `en-US-AriaNeural` |
| Стиль субтитров | `config.json` → `subtitleStyle`: `clean` (сейчас), `box` (плашка), `pill` (жёлтая подсветка) |
| Скорость речи | `config.json` → `rate`, например `+8%` |
| Время публикации | `config.json` → `times` (и cron в `produce.yml`, в UTC) |
| История | `state/history.json` |

## Важно для монетизации

YouTube не монетизирует шаблонный массовый контент. Поэтому:
- каждый сценарий уникален и проходит через тебя (`+`);
- раз в неделю выкладывай длинный сборник 8–12 минут со своим голосом (вступление 20–30 с);
- отвечай на комментарии «Why B?».

## Файлы

```
factory/
  main.py        produce / preview / drafts / sync / validate
  video.py       таймлайн, кадры, звук, FFmpeg
  gfx.py         12 локаций, персонажи, атмосфера (дождь, звёзды, огни)
  tts.py         озвучка edge-tts + тайминги слов
  sfx.py         синтезированные звуковые эффекты
  drafts.py      Gemini → черновики → одобрение в Telegram
  bank.py        банк сценариев, проверка, история
  meta.py        заголовок, описание, 5 хештегов
  publish/       youtube.py, telegram.py
stories/stories.json   очередь сценариев
config.json            голос, время, хештеги
```
