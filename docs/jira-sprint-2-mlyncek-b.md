# Jira úlohy – Mlynček B (šprint 2: rovnaký rozsah ako Mlynček A nad vlastným jadrom)

**Cieľ šprintu:** Mlynček B ponúka cez rovnaké rozhranie rovnaký rozsah ako Mlynček A, ale nad vlastným jadrom (atomické jednotky → LO s hodnotením a regeneráciou → graf prerekvizít a pojmov): všetky režimy rozdelenia do hodín, všetky typy otázok, jazyk výstupu, voliteľné OCR, odolnosť vo viacerých kontajneroch a Laravel prepnutý z mocku na skutočnú službu.

**Zásada:** S Mlynčekom A je spoločné iba rozhranie (endpointy, `options`, stavy, kódy chýb, tvar `units` a reportu a kódy varovaní, ktoré Laravel ukazuje učiteľovi). Spracovanie je vlastné: nové funkcie stoja na jadre B a jadro sa nemení. Každá úloha uvádza, z ktorej časti jadra vychádza.

Predchádzajúci šprint (úlohy 1–7, prototyp integrácie) je v [jira-sprint-mlyncek-b.md](jira-sprint-mlyncek-b.md). Návrh je v [api-design.md](api-design.md) (kap. 6–8) a ciele kvality v [baseline-quality.md](baseline-quality.md).

| # | Úloha | Priorita | Odhad (MD) | Závisí od |
| --- | --- | --- | --- | --- |
| 1 | Nové typy otázok nad learning objektmi B | High | 1,5–2 | – |
| 2 | Rozdelenie do hodín podľa grafu prerekvizít B | High | 3–3,5 | 1 (poradie typov v hodine) |
| 3 | Jazyk výstupu a voliteľné OCR v extrakcii B | Medium | 2 | – |
| 4 | Výstup units a report podľa DB ECEH (doladenie) | Medium | 1–1,5 | 1, 2 |
| 5 | Odolnosť a viac workerov | Medium | 1,5–2 | – |
| 6 | Nasadenie s ECEH, prepnutie Laravelu a aktualizácia špecifikácie | High | 1,5–2 | 1–5 |
| 7 | Riadiace znaky vo výstupe (PostgreSQL jsonb v ECEH) | High | 0,5 | – |
| 8 | Kontrola počtu strán pri uploade | Medium | 0,5 | – |
| 9 | Úplný integračný test cez aplikáciu ECEH (všetky režimy rozdelenia) | High | 0,5–1 | 6, 7, 8 |
| 10 | Zlyhanie jednej dávky LLM nezhodí celú úlohu | Low | 1–1,5 | – |
| 11 | Prepínanie medzi Groq a školským LLM serverom FIIT jedným nastavením (profil) | High | 0,5–1 | – |
| 12 | Ochrana pred zdegenerovanou odpoveďou modelu | Medium | 0,5–1 | 11 |
| 13 | Porovnanie kvality: Groq vs. model FIIT | Medium | 1 | 11, 12 |
| 14 | Škálovanie kroku grafu pre veľké dokumenty | Medium | 1,5–2 | – (meranie pred zmenou) |
| 15 | Kontrola preformulovania pri dvoch správnych možnostiach | High | 0,5 | – |

Úlohy 7–13 pribudli 30. 11. 2026 po lokálnom integračnom teste s ECEH a po porovnaní s novou verziou Mlynčeka A (29. 11.). Odporúčané poradie: 11 → 12 → 7 → 8 → 9 → 13, úloha 10 ak ostane čas.

---

## 1. Nové typy otázok nad learning objektmi B

Jadro B ostáva bez zmeny: 1 atomická jednotka → 1 LO → 1 otázka. LO už dnes obsahuje otázku, odpoveď a nápovedu a B už dnes vytvára otázky `choice` (LO s MC možnosťami) a `open` (ostatné LO). Úloha iba dopĺňa, čo v kontrakte chýba, a robí to okolo jadra, nie v ňom:

- `choice` s viacerými správnymi možnosťami: rozšírenie dnešného kroku MC variantov, ak jednotka viac správnych odpovedí pripúšťa; inak ostáva jedna správna ako dnes.
- `no_answer` (úloha bez vyhodnotenia): nový malý krok po grafe, jedna úloha zo skupiny LO s rovnakým pojmom `anchor` (graf pojmov B). Generovanie a filter LO sa nemenia.
- `per_section`: B dáva jednu otázku na LO (LO je atomické, viac otázok k jednému faktu by sa opakovalo). Pri `per_section > 1` je v reporte varovanie, ako dnes.

Nápovedy ostávajú dve: prvú (zdroj, teda súbor a strana) vytvorí kód, druhú napíše LLM. Druhá nápoveda je vlastnosť B. Časy sa orežú na rozsahy podľa typu (kap. 7). Nové volania LLM bežia súbežne (`map_batches`).

Akceptačné kritériá:

- extrakcia jednotiek, generovanie, hodnotenie a filter LO a graf fungujú rovnako ako doteraz (snapshot týchto častí sa nemení),
- `choice` má aspoň 2 možnosti a aspoň 1 správnu, `open` má práve 1 položku a `no_answer` žiadnu,
- `no_answer` vzniknú pri skupinách LO s rovnakým `anchor`, ak ich `questions.types` obsahuje; varovanie `question_type_unsupported` sa už neobjavuje,
- testy s falošným LLM pre viac správnych možností a pre `no_answer`; nová nahrávka iba pre nové volania,
- na `Testing_text.pdf` 2 behy splnia ciele baseline B (faithfulness `gpt-oss-120b` ≥ 4,31, podiel LO, ktoré prejdú filtrom, ≥ 93,6 %).

## 2. Rozdelenie do hodín podľa grafu prerekvizít B

Rozdelenie stojí na grafe prerekvizít a grafe pojmov, ktoré B už vytvára (kap. 8):

- **Poradie LO** je topologické poradie grafu prerekvizít. Pri zhode rozhoduje súbor a strana atomickej jednotky.
- **Témy** sú komunity v grafe pojmov (Louvain). LO sa k téme priradí podľa svojho pojmu `anchor`.

Režimy (kontrakt rovnaký ako pri Mlynčeku A):

- `single`: jedna hodina,
- `lessons`: `lesson_count` súvislých úsekov s čo najrovnomernejšou dĺžkou; rez je radšej na hranici témy,
- `topics`: hodina = komunita; veľké komunity sa rozdelia, malé susedné sa spoja,
- `syllabus`: zoznam hodín so stranami (`D1:1-10`), ktoré sa porovnajú so stranami atomických jednotiek, inak sa LO priradí podľa podobnosti (MiniLM). Text `syllabus_text` LLM iba prevedie na zoznam hodín.

`lesson_minutes` sa prijme, ale počet hodín neurčuje (rovnako ako pri Mlynčeku A). Názov a popis hodiny vytvorí LLM podľa LO v hodine, aj v režime `single`. V hodine idú otázky v poradí LO a pri jednom LO najprv `choice`, potom `open` a nakoniec `no_answer`. Varovania, ktoré Laravel ukazuje učiteľovi, majú rovnaké kódy ako pri Mlynčeku A. Rozdelenie nikdy nespôsobí zlyhanie úlohy: pri chybe sa použije záloha `topics` alebo náhradné názvy. Pribudne krok `split`.

Akceptačné kritériá:

- žiadna hodina neporuší prerekvizity z grafu B; pri sylabe učiteľa je porušenie iba varovanie,
- žiadna hodina nie je prázdna,
- `lessons` vráti `lesson_count` hodín, alebo menej s varovaním,
- `topic` (komunita z grafu pojmov) je vyplnené v reporte v `sections` aj v `question_meta`,
- unit testy pokrývajú všetky režimy vrátane cyklov, prázdneho vstupu, neplatného sylabu a strany `D3` pri dvoch súboroch (400 `invalid_options`),
- varovanie `split_mode_unsupported` sa už neobjavuje.

## 3. Jazyk výstupu a voliteľné OCR v extrakcii B

Krok `language` (`auto` / `sk` / `en`; pri `auto` sa jazyk rozpozná z textu). Jazyk dostanú prompty B (extrakcia jednotiek, LO, hodnotenie, otázky) aj texty, ktoré píše kód („Zdroj“ / „Source“, „strana“ / „page“). Na slovenskom texte treba overiť normalizáciu pojmov (spaCy) a prah deduplikácie jednotiek, lebo na nich stojí graf.

OCR (`extraction.ocr`) spracuje strany PDF a obrázky v PPTX bez textu. Výsledok ide do rovnakých sekcií ako dnes. Image sa dá zostaviť s OCR aj bez neho (build argument) a `/v1/info` hlási `ocr_available`.

Akceptačné kritériá:

- slovenský aj anglický dokument dajú jednotky, LO aj otázky v správnom jazyku,
- naskenovaný PDF s OCR dá jednotky so správnymi stranami, bez OCR skončí `extraction_failed`,
- image bez OCR naštartuje bez OCR knižníc a `extraction.ocr = true` v ňom vráti 400 `invalid_options`,
- testy bežia bez skutočného LLM.

## 4. Výstup units a report podľa DB ECEH (doladenie)

Príliš dlhé `name`, `description` alebo `choices` sa najprv skrátia jedným volaním LLM (kap. 6, bod 2). Ak je text stále dlhší, `name` sa skráti na koniec slova a pri ostatných poliach sa otázka vyradí s varovaním `field_too_long`. Názov nápovedy má najviac 50 znakov.

Report ukazuje to, čo má iba B:

- `sections` = atomické LO s typom, tvrdením, prerekvizitami z grafu a témou,
- `quality` zo skóre hodnotenia B,
- väzbu otázok na LO (`question_meta`, v ECEH `lo_ref`).

Akceptačné kritériá:

- každý výstup prejde JSON schémou a limitmi stĺpcov ECEH,
- nebezpečné HTML sa do výstupu nedostane,
- report obsahuje každé LO aj každú otázku práve raz,
- testy pokrývajú dlhé texty a nebezpečné HTML z falošného LLM.

## 5. Odolnosť a viac workerov

Worker počas behu obnovuje heartbeat úlohy v Redise s expiráciou. Obnova po reštarte preberá iba úlohy s vypršaným heartbeatom, takže môže bežať viac workerov naraz (`docker compose up --scale worker=N`). Pribudne skript, ktorý scenáre výpadkov overí v kontajneroch s nahratými alebo falošnými odpoveďami LLM, teda bez nákladov.

Akceptačné kritériá: v kontajneroch prejde týchto 8 scenárov:

- reštart API hneď po odpovedi 202,
- reštart Redisu počas behu,
- pád workera (úloha pokračuje z checkpointu),
- druhý pád workera (`worker_lost`),
- zrušenie bežiacej úlohy,
- zrušenie čakajúcej úlohy,
- retry po `failed`,
- opakovanie webhooku.

Dva workery navyše nespracujú tú istú úlohu dvakrát.

## 6. Nasadenie s ECEH, prepnutie Laravelu a aktualizácia špecifikácie

Nasadenie s Adelou podľa [integracny-test-eceh.md](integracny-test-eceh.md). Laco prepne Laravel z mocku na Mlynček B, s rovnakým kódom ako pre Mlynček A. Patrí sem aj README, zapracovanie zmien do špecifikácie (Confluence a `docs/api-design*.md`) podľa zoznamu zmien a záverečné meranie kvality.

Akceptačné kritériá:

- `docker compose up` na čistom stroji spustí službu a `/health` vráti 200 do 60 s,
- Laravel vytvorí úlohu, dostane webhooky a uloží výsledok,
- špecifikácia zodpovedá implementácii a pomenúva, čím sa B líši od A: atomické jednotky, LO s hodnotením a regeneráciou, graf prerekvizít a pojmov, tematický celok = atomické LO s jednou otázkou, dve nápovedy, vstupy PPTX a HTML, kroky `units` a `graph`,
- 2 behy na `Testing_text.pdf` splnia ciele z baseline.

### Zistenia z lokálneho integračného testu (26. a 30. 11. 2026)

ECEH (Laravel, frontend) a Mlynček B bežali spolu vo WSL v jednej Docker sieti (postup: `MLYNCEK-B-SETUP.md` v priečinku `ecehub`).

- **26. 11.:** celý reťazec prešiel: aplikácia ECEH → Laravel → Mlynček B → Groq, webhooky s podpisom prijaté (`204`), výsledok uložený v ECEH (172 otázok: 133 `choice`, 10 `open`, 29 `no_answer`, typy a odpovede v DB správne). Frontend vtedy nevedel uložiť návrh do novej hodiny ani upravovať otázky v návrhu; od 29. 11. to vie.
- **30. 11.:** po aktualizácii Laravelu (SCRUM-150) ECEH skrylo generovanie (`generation-capabilities` → `service_unavailable`). Príčina: Laravel číta limity z `GET /v1/info` a vyžaduje `limits.max_pages`, ktoré B neposielal (v prílohe A a u Mlynčeka A je).

**Hotové v B (30. 11.):** nastavenie `LOGEN_MAX_PAGES` (predvolene 300), `/v1/info` posiela `limits.max_pages`, test, README a `.env.example`.

**Zostáva v B:** kontrola počtu strán pri uploade (úloha 8) a úplný integračný test cez aplikáciu (úloha 9).

**Pre tím (mimo B):**

- [ ] Frontend volá `POST /api/generations/{id}/cancel` (tlačidlo **Zastaviť generovanie**), backend takú trasu nemá, takže zastavenie z aplikácie zlyhá. Nahlásiť Lacovi (backend) a frontendu.

## 7. Riadiace znaky vo výstupe (PostgreSQL jsonb v ECEH)

ECEH ukladá `units` aj report do PostgreSQL `jsonb`, ktorý odmietne znak `\u0000`. Mlynček A na to narazil pri učebnici jazyka C (otázky o `'\0'`): Laravel výsledok neuložil (`result_collection_failed`). B dnes v textoch rieši iba HTML (`questions/text_safety.py`), riadiace znaky nie. Môžu prísť z odpovede LLM aj z textu PDF.

Krok vlastný B na konci výstupu (`units_output`): z každého textu výstupu (zadanie, možnosti, nápovedy, názov otázky, názov a popis hodiny, texty reportu vrátane varovaní) sa odstránia riadiace znaky C0 okrem `\t`, `\n`, `\r` a osamotené náhradné znaky (surrogates). Jadro (jednotky, LO, hodnotenie, graf) sa nemení.

Akceptačné kritériá:

- test s falošnou odpoveďou LLM, ktorá obsahuje `\u0000` a iné riadiace znaky v zadaní, možnosti, nápovede a názve hodiny: výstup ich neobsahuje a prejde schémou,
- `json.dumps` výsledku ani reportu neobsahuje `\u0000`,
- tabulátor a nové riadky ostanú, snapshot `c_memory` sa nemení.

**Hotové (16. 12. 2026, necommitnuté):** `questions/text_safety.py` `strip_control_chars` odstráni riadiace znaky C0 okrem `\t`, `\n`, `\r` a osamotené náhradné znaky (surrogates) zo všetkých reťazcov (aj kľúčov). `units_output.build_units_and_report` ho použije dvakrát: na výsledok pipeline hneď na začiatku (knižnica nh3 na osamotenom náhradnom znaku spadla skôr, než by sa text vyčistil na konci) a na hotové `units` a report pred kontrolou schémou. Testy: falošné LLM s `\u0000`, `\u0001`, `\u0007`, `\u001b` a `\ud800` v zadaní, možnosti, nápovede, názve otázky, úlohe bez odpovede, hodine a varovaní; `json.dumps` výsledku ani reportu ich neobsahuje, tabulátor, nové riadky aj zápis `'\0'` ostanú. Snapshot `c_memory` aj kazeta bez zmeny, všetkých 470 testov prechádza. **Úloha 7 hotová.**

## 8. Kontrola počtu strán pri uploade

Od 30. 11. B posiela v `/v1/info` limit `limits.max_pages` (`LOGEN_MAX_PAGES`, predvolene 300), ktorý Laravel vyžaduje (SCRUM-150). Limit sa však pri uploade zatiaľ nekontroluje, stráži ho iba Laravel. Podľa špecifikácie (`api-design.md`, limity vstupu) a rovnako ako Mlynček A má služba úlohu s priveľa stranami odmietnuť.

Pri `POST /v1/jobs` sa spočíta počet strán všetkých súborov (PDF strany, PPTX snímky, HTML sekcie, rovnako ako pri extrakcii). Nad limitom → `413 file_too_large` s `details.max_pages` a `details.pages`, úloha nevznikne.

Akceptačné kritériá:

- testy pre PDF, PPTX a HTML: presne na limite úloha vznikne, o stranu viac → `413` s `details`,
- súčet cez viac súborov, `LOGEN_MAX_PAGES` sa dá zmeniť,
- README a príloha A (s dovolením) opisujú správanie.

## 9. Úplný integračný test cez aplikáciu ECEH (všetky režimy rozdelenia)

Posledné kritérium úlohy 6 overené celé v aplikácii ECEH (frontend z 29. 11. vie ukladať do nových hodín a upravovať návrh). Postup: `MLYNCEK-B-SETUP.md` (priečinok `ecehub`) a runbook backendu `runbooks/generation-verification.md` (SCRUM-85). Dokument `c_memory` uložený ako PDF (cca 30 volaní LLM na režim; na serveri FIIT bez nákladov, úloha 11).

Akceptačné kritériá:

- prejdú všetky 4 režimy: `single`, `lessons` (2 hodiny), `topics`, `syllabus` (s rozsahom strán),
- v návrhu funguje odznačenie, úprava, odstránenie a zmena poradia otázok a výsledok sa uloží do nových aj existujúcich hodín,
- otázky sa zobrazia v zozname otázok vytvorených generovaním a dajú sa označiť ako skontrolované,
- výsledky (ID generovaní, stav, počty otázok podľa typu, varovania) sú zapísané v tejto úlohe, odchýlky ako nové úlohy alebo hlásenia tímu.

## 10. Zlyhanie jednej dávky LLM nezhodí celú úlohu

Dnes v B zlyhá celá úloha (`llm_error`), ak jedno volanie LLM v jadre (jednotky, LO, hodnotenie, otázky) neuspeje ani po všetkých pokusoch. Pri dlhom dokumente sa tak stratí celý beh kvôli jednej odpovedi. Mlynček A od 29. 11. v takom prípade iba vynechá dotknutú časť a pridá varovanie.

V B: dávka, ktorá zlyhá po všetkých pokusoch, sa vynechá (jej jednotky, LO alebo otázky chýbajú) a report dostane varovanie s počtom vynechaných položiek. Úloha zlyhá (`llm_error`) iba vtedy, ak neostane nič, alebo pri chybe konfigurácie (`LLMConfigError`: kľúč, model). Algoritmus jadra sa nemení, mení sa iba spracovanie chyby.

Akceptačné kritériá:

- testy s falošným LLM: jedna dávka trvalo zlyhá → úloha `completed`, varovanie v reporte, ostatné výsledky nezmenené,
- všetky dávky zlyhajú alebo zlý kľúč → `llm_error` ako dnes,
- checkpoint: po reštarte sa vynechaná dávka skúsi znova.

## 11. Prepínanie medzi Groq a školským LLM serverom FIIT jedným nastavením (profil)

Groq ostáva predvolený poskytovateľ. Školský server FIIT (`https://llm.fiiture.sk`, Open WebUI s rozhraním kompatibilným s OpenAI, bez nákladov pre študentov) sa dá použiť už dnes, ale prepnutie znamená zmeniť v `fastapi/.env` päť riadkov (URL, kľúč, model, hodnotiace modely, súbežnosť) a späť ich vrátiť. Úloha to zjednoduší na jedno nastavenie. Rozhodnutie autora (2. 12. 2026): stačí prepínať celý beh medzi Groq a FIIT; miešanie poskytovateľov v jednom behu (napr. hodnotenie Groq + FIIT) sa nerobí, pôvodný návrh s `@fiit` je zrušený.

Stav servera 30. 11. 2026 (overené vlastným kľúčom): API je na `https://llm.fiiture.sk/api` (`/models`, `/chat/completions`), dostupné modely `nvidia/Gemma-4-26B-A4B-NVFP4` (všeobecný) a `cyankiwi/Qwen3-Coder-30B-A3B-Instruct-AWQ-4bit` (na kód). Krátka skúšobná otázka (malloc v C, odpoveď v JSON): oba modely odpovedali správne a platným JSON, každý za cca 0,2 s (7 a 19 výstupných tokenov; skutočné volania pipeline sú oveľa dlhšie). Ktoré modely sú aktívne, určuje administrátor, preto sa zoznam môže meniť.

Návrh: nastavenie `LOGEN_LLM_PROFILE` = `groq` (predvolené, správanie ako dnes) alebo `fiit`. Profil `fiit` nastaví URL `https://llm.fiiture.sk/api`, kľúč z `LOGEN_FIIT_API_KEY` (dnes je kľúč v `.env` pod menom `LOGEN_PROVIDER_FIIT_API_KEY`, premenuje sa), generujúci model `nvidia/Gemma-4-26B-A4B-NVFP4`, hodnotiace modely Gemma + `cyankiwi/Qwen3-Coder-30B-A3B-Instruct-AWQ-4bit` a súbežnosť 4. Výslovne zadané `LOGEN_LLM_MODEL`, `LOGEN_LLM_MODEL_EVAL` a `LOGEN_LLM_MAX_CONCURRENCY` majú prednosť pred profilom. Prepnutie = zmena jedného riadku a reštart Mlynčeka (`docker compose … up -d`). K tomu limit času na jedno volanie (`LOGEN_LLM_TIMEOUT_S`), lebo dnes sa neposiela a pomalší zdieľaný server môže volanie držať minúty. `/v1/info` a report uvádzajú aktívny profil a modely (bez kľúčov).

Akceptačné kritériá:

- bez nového nastavenia (alebo s `groq`) sa správanie nemení (rovnaké prompty, snapshot `c_memory` sa nemení),
- testy: profil `fiit` dá správnu URL, modely a súbežnosť; výslovné nastavenia majú prednosť; neznámy profil alebo `fiit` bez kľúča → zrozumiteľná chyba konfigurácie pri štarte, nie až v úlohe,
- model, ktorý administrátor FIIT práve vypol (`404` / model not found), dá zrozumiteľnú chybu konfigurácie (`LLMConfigError`) s menom modelu,
- kľúče sa nikde nevypíšu (log, report, `/v1/info`),
- jedna malá skutočná úloha (`c_memory`) prejde s každým profilom,
- README, `.env.example` a návod `MLYNCEK-B-SETUP.md` opisujú prepínanie; blok „ACTIVE: FIIT“ v `.env` sa nahradí jedným riadkom.

**Hotové v kóde (2. 12. 2026, necommitnuté):** `lo_pipeline/config.py` (`LOGEN_LLM_PROFILE`, `LOGEN_FIIT_API_KEY`, `LOGEN_LLM_TIMEOUT_S`, konštanty `FIIT_*`, validátor profilu), `llm/service.py` (`timeout` sa posiela iba pri nastavení), `/v1/info` `models` (`profile`, `llm_provider`, `llm`, `eval`, `embeddings`; tvar podľa prílohy A), kontrola nastavení pri štarte `api` aj `worker` (worker zapíše aktívny profil do logu). Chybové hlásenia nastavení už nevypisujú vstup (`hide_input_in_errors`), predtým mohol byť v logu kľúč; platí aj pre nastavenia služby (tajomstvo webhookov, kľúče API, heslo Redisu). Testy `tests/test_llm_profile.py` (14), všetkých 458 testov prechádza, snapshot aj kazeta bez zmeny. README, `.env.example` a návod `MLYNCEK-B-SETUP.md` (časť 5.0) opisujú prepínanie. Pozor: knižnica OpenAI sama opakuje volanie po vypršaní limitu ešte 2-krát, jeden pokus B teda môže trvať až 3× `LOGEN_LLM_TIMEOUT_S`. Overené 2. 12.: `.env` autora prevedený na `LOGEN_LLM_PROFILE=fiit`, nový image; skutočná úloha `c_memory` s profilom `fiit`: hotová za 38 s, 15 otázok, 17 volaní iba na `llm.fiiture.sk`; s profilom `groq` (qwen): hotová za 61 s, 15 otázok, 34 volaní iba na `api.groq.com`. Prepnutie = jeden riadok + reštart, worker aj `/v1/info` ukazujú aktívny profil. **Úloha 11 hotová.**

**Doplnok 16. 12. 2026:** FIIT vypol model `cyankiwi/Qwen3-Coder-30B-A3B-Instruct-AWQ-4bit` a pridal `RedHatAI/Qwen3.8-27B-NVFP4` (dostupné: Gemma-4-26B, Qwen3.8-27B, Qwen3-Embedding-0.6B). Server spracuje naraz najviac 2 požiadavky, ďalšie čakajú (pri súbežnosti 6 bez chýb, Qwen v priemere 35 s na volanie). Vypnutý model FIIT vracia `400` s `Model not found`, nie `404`, preto ho klient nespoznal ako chybu konfigurácie a volanie opakoval 6-krát, kým úloha zlyhala (`llm_error`) – kritérium „vypnutý model → `LLMConfigError`“ teda pre FIIT neplatí, treba doplniť. Aj predvolené hodnotiace modely profilu `fiit` (`FIIT_EVAL_MODELS` v `config.py`) ešte obsahujú vypnutý Qwen3-Coder; dnes ich prepisuje `LOGEN_LLM_MODEL_EVAL` v `.env`.

## 12. Ochrana pred zdegenerovanou odpoveďou modelu

Mlynček A zistil, že model Gemma na serveri FIIT sa občas zasekne a píše iba medzery a nové riadky až po limit výstupu (desaťtisíce tokenov, minúty na volanie). B by takú odpoveď čakal do konca a potom ju zahodil ako neplatný JSON.

Vlastné riešenie B v `llm/service.py`: odpoveď s veľmi dlhým behom bielych znakov (nastaviteľný limit) sa považuje za neúspešný pokus a volanie sa zopakuje podľa bežných pravidiel. Pri serveri, ktorý to podporuje, sa odpoveď číta priebežne (stream) a preruší sa hneď, nie až na limite. Kód Mlynčeka A sa nepreberá.

Akceptačné kritériá:

- test s falošnou odpoveďou plnou medzier: pokus sa zopakuje, po vyčerpaní pokusov `LLMError` ako pri inej chybe,
- bežné odpovede (aj s odsadeným JSON) sa nezmenia, snapshot sa nemení,
- pri streame sa zdegenerovaná odpoveď preruší skôr ako na limite tokenov (test s falošným streamom).

## 13. Porovnanie kvality: Groq vs. model FIIT

Pre tím aj bakalársku prácu: ako sa mení kvalita, keď celý beh ide na serveri FIIT namiesto Groq. Dokument `Testing_text.pdf`, rovnaké nastavenia ako pri baseline. Keďže sa poskytovatelia v jednom behu nemiešajú (úloha 11), každý profil hodnotia iné modely, takže skóre hodnotenia nie sú priamo porovnateľné; porovnáva sa aj podiel LO, ktoré prejdú filtrom, čas, počet volaní, chyby a ručná kontrola vzorky otázok.

Behy (každý dvakrát): (a) profil `groq` (generuje qwen, hodnotí qwen + gpt-oss, ako baseline); (b) profil `fiit` bez nákladov (generuje Gemma, hodnotí Gemma + Qwen3-Coder). Pri behu b hodnotí Gemma aj vlastné otázky, čo treba pri výklade výsledkov uviesť. Voliteľne (d): generovanie Qwen3-Coder na programátorskom materiáli (napr. `c_memory`, kniha o C), či dáva lepšie otázky ku kódu ako Gemma. Pred behmi odhad počtu volaní a nákladov na Groq (časť na FIIT je bez nákladov).

Akceptačné kritériá:

- výsledky (podiel LO, ktoré prejdú filtrom, faithfulness podľa hodnotiaceho modelu, čas, počet volaní, chyby) zapísané v `baseline-quality.md` v novej časti,
- porovnanie s cieľmi baseline (pass ≥ 93,6 %, faithfulness `gpt-oss-120b` ≥ 4,31) a odporúčanie, či je server FIIT použiteľný ako hlavný alebo iba záložný.

## 14. Škálovanie kroku grafu pre veľké dokumenty

Pri testovaní reálneho používania (2. 12. 2026) vznikla požiadavka generovať z celých kníh (300 až 700 strán, aj dve naraz). Krok grafu prerekvizít to dnes nezvládne: `graph/builder.py` (`build_layered_learning_paths`) porovná každý LO s každým (dvojitý cyklus cez všetky LO) a každá dvojica s aspoň dvomi spoločnými kľúčovými slovami je kandidát, ktorý overuje LLM (10 dvojíc na volanie). Práca aj počet volaní teda rastú zhruba s druhou mocninou počtu LO.

Odhad: 15-stranové PDF dalo 143 LO (cca 9,5 na stranu) a krok grafu trval 60 s. Pri 1 000 stranách by bolo cca 9 500 LO, teda cca 90 miliónov porovnaní dvojíc namiesto cca 20 000, a počet kandidátov na overenie by narástol podobne. Ostatné kroky rastú zhruba lineárne (cca 15 volaní LLM na stranu).

Návrh (rozhodne autor, lebo ide o jadro B): každý LO sa porovná iba s obmedzeným počtom najbližších LO podľa embeddingu (napr. top-k susedov) a s LO s rovnakým pojmom `anchor`, nie so všetkými; počet kandidátov na LO má hornú hranicu. Pravidlá vrstiev a smer hrany ostávajú. Najprv meranie: behy na cca 50 a 150 stranách (server FIIT, bez nákladov) a čas kroku grafu, počet kandidátov a overených hrán podľa počtu LO.

Odporúčanie pre používanie, kým úloha nie je hotová: generovať po kapitolách alebo častiach (50 až 150 strán na jedno generovanie, všetko do toho istého predmetu). Tak sa nenarazí ani na ďalšie limity veľkých dokumentov: 300 strán na generovanie (`LOGEN_MAX_PAGES`, Laravel ho číta z `/v1/info`), 50 MB na súbor (Laravel aj B), 6 h na úlohu (`LOGEN_JOB_TIMEOUT_S`), najviac 30 hodín v režimoch `lessons` a `syllabus` a najviac 100 hodín v jednom uložení (Laravel), a pri tisícoch volaní aj zlyhanie celej úlohy pre jednu chybnú odpoveď (úloha 10).

**Meranie pred zmenou (2. 12. 2026, generovanie 6 v ECEH):** `thinkjava2.pdf`, 371 strán, server FIIT (generuje Gemma, hodnotí Gemma + Qwen3-Coder), súbežnosť 4. Spolu 43,2 min a 3 050 volaní LLM bez jedinej chyby. 1 136 jednotiek → 973 LO → 1 156 otázok. Časy krokov: `units` 3,4 min, `learning_objects` 6,2 min, `lo_evaluation` 4,8 min, **`graph` 26,0 min (60 %)**, `questions` 2,1 min, `split` 0,6 min. Graf: 973 LO, cca 946 000 dvojíc, 21 591 kandidátov (2,3 % dvojíc; ich výber trval iba 11 s), cca 2 160 volaní na overenie (cca 70 % všetkých volaní), potvrdených 3 167 hrán (15 % kandidátov). Celá cena kroku je teda v overovaní cez LLM, nie v porovnaní dvojíc. Pri dvoch knihách (cca 2 000 LO) by kandidátov bolo zhruba 4× viac.

**Možnosti na porovnanie** (každú merať na dátach generovania 6, kde sú LO uložené a kandidáti sa dajú presne zopakovať bez LLM; rozhodnutia LLM z tohto behu sú referencia súčasnej metódy):

- **(a) Menej kandidátov:** top-k susedov podľa embeddingu a horná hranica kandidátov na LO (návrh vyššie).
- **(b) Viac dvojíc v jednom volaní:** dnes nesie každá dvojica celú otázku a odpoveď oboch LO, 10 dvojíc na volanie; text jedného LO sa v behu 6 poslal v priemere cca 44-krát. Kandidáti sa zoskupia podľa LO: text každého LO ide v dávke raz s číslom a dvojice iba ako čísla. Odhad: cca polovica tokenov na dvojicu a 20–40 dvojíc na volanie, teda cca 600–1 000 volaní namiesto 2 160. Riziko: pri veľkej dávke model dvojice vynecháva alebo zamieňa; kontrola počtu a poradia odpovedí ostáva.
- **(c) Klasifikátor nad embeddingmi:** samotné vektory LLM poslať nemožno (model číta iba text; 384 čísel MiniLM by bolo cca 1 500 tokenov, viac ako text LO). Vektory sa však dajú použiť namiesto LLM: jednoduchý klasifikátor (napr. logistická regresia nad embeddingmi oboch LO, ich podobnosťou, vrstvou a centralitou) naučený na 21 591 rozhodnutiach LLM z behu 6 (3 167 áno, 18 424 nie). Zhoda s LLM sa zmeria bez volaní LLM; ak je spoľahlivý, LLM dostane iba dvojice, pri ktorých si klasifikátor nie je istý. Pozor: rozhodnutia LLM nie sú referenčná pravda, meria sa teda zhoda s LLM, nie správnosť (pozri výskumný zámer DP, VO1).

(a) a (b) sa dajú kombinovať (menej kandidátov × menej volaní na kandidáta), (c) je samostatný experiment.

Akceptačné kritériá:

- meranie pred zmenou a po nej (50 a 150 strán, prípadne viac): čas kroku grafu, počet porovnaní, kandidátov a volaní LLM; po zmene rastú zhruba lineárne s počtom LO,
- možnosti (a) a (b) porovnané na dátach behu 6: počet volaní, čas a zhoda potvrdených hrán so súčasnou metódou (presnosť, úplnosť); (c) ako voliteľný experiment s rovnakými metrikami,
- na `Testing_text.pdf` sa graf a rozdelenie do hodín zmenia iba málo: podobný počet overených hrán, poradie LO v hodinách stále rešpektuje prerekvizity, ciele baseline ostanú splnené,
- testy s falošným LLM: horná hranica kandidátov na LO platí, malý dokument dá rovnaké kandidátne hrany ako dnes (ak je ich menej ako hranica),
- `docs/api-design.md` (kap. 8, s dovolením) a README uvádzajú limit kandidátov a odporúčanie generovať po častiach.

## 15. Kontrola preformulovania pri dvoch správnych možnostiach

Pri testovaní (generovanie 6, `thinkjava2.pdf`, model Gemma na serveri FIIT) mali niektoré otázky `choice` dve správne možnosti, ktoré hovoria to isté inými slovami, napr. „Compile-time errors are separate from run-time errors and logic errors.“ a „… are distinct from …“, alebo „The logical NOT operator“ a „The ! operator“. Študentovi stačí nájsť synonymum. Z 694 otázok `choice` malo 154 (22 %) dve správne možnosti a pri 79 z nich (cca polovica) majú obe správne možnosti spoločných aspoň 60 % slov (38 aspoň 80 %).

Príčina: dve správne možnosti vznikajú od 26. 11. priamo v kroku MC variantov (`lo/generator.py`, `two_correct_options`). Kontrola tam odmietne iba dve rovnaké texty. Kontrola preformulovania (prekryv slov ≥ 0,6) bola v pôvodnom samostatnom kroku `questions/multi_correct.py`, ktorý sa vtedy zmazal. Prompt bol ladený iba na modeloch na Groq.

Riešenie v `two_correct_options`: ak dve správne možnosti hovoria to isté, LO dostane jednu správnu možnosť ako bez tejto funkcie. Kým úloha nie je hotová, dá sa funkcia vypnúť: `LOGEN_TWO_CORRECT_SHARE=0`.

**Hotové (2. 12. 2026, necommitnuté):** `lo/generator.py` `is_rewording`: dve správne možnosti sa odmietnu, ak (1) kratšia z nich má aspoň 75 % obsahových slov (bez stop slov NLTK) spoločných s druhou (`REWORDING_WORD_OVERLAP`), alebo (2) podobnosť MiniLM je aspoň 0,85 (`REWORDING_SIMILARITY`, lokálny model, bez volania LLM), alebo (3) jedna z nich nepridáva žiadne obsahové slovo, ktoré nie je už v otázke alebo v druhej správnej možnosti (`adds_nothing_new`: iba opakuje otázku, teda nie je samostatný fakt; limit 1 nové slovo, pri 2 by sa odmietali dobré rozdelenia). Prahy určené na 154 dvojiciach z behu 6: odmietnutie dobrého rozdelenia stojí iba druhú správnu možnosť, ponechanie preformulovania dáva zlú otázku, preto prahy uprednostňujú odmietnutie. Pôvodné pravidlo (prekryv slov ≥ 0,6 so stop slovami) odmietalo aj dobré rozdelenia krátkych viet s rovnakým podmetom. Ak sa podobnosť MiniLM nedá vypočítať, platí iba kontrola slov.

Náhrada pri odmietnutí: ak LLM napísal aspoň 3 nesprávne možnosti, použijú sa (4 možnosti, 1 správna); ak iba 2 (bežné pri `[TWO CORRECT]`), vznikne otázka s 3 možnosťami a 1 správnou (v reporte varovanie `choice_options_unavailable`). Predtým takýto LO nedostal žiadne možnosti a stal sa z neho potichu `open`.

Výsledok na behu 6 (bez LLM): odmietnutých 75 zo 154 (49 podľa prekryvu slov, 10 „nepridáva nič nové“, 16 iba podľa MiniLM), ponechaných 79. Overenie na serveri FIIT (generovanie 7, skrátené Think Java, 148 LO, po zavedení kontrol 1 a 2): zo 34 LO určených na dve správne možnosti 18 odmietnutých (15 → 3 možnosti, 3 → 4 možnosti, žiadny LO bez možností), 16 ponechaných; medzi nimi ešte 2 zlé (napr. „… there is only one copy of a class variable.“ pri otázke „Why does a class variable … maintain only one copy …?“), ktoré zachytila až kontrola 3. Pri modeli Gemma zostáva cca 1 z 7 ponechaných dvojíc slabé preformulovanie (MiniLM 0,77–0,81, v rovnakom rozsahu ako dobré rozdelenia); príčina je v prompte (rozdeľuje aj odpovede s jedným faktom), možné pokračovanie: prompt, v ktorom LLM môže pri `[TWO CORRECT]` odpovedať „jeden fakt“ a napísať 3 nesprávne možnosti (vyžaduje novú nahrávku testov). Zachytené napr. „separate“ / „distinct“, „logical NOT“ / „!“, „less efficient“ / „lower efficiency“, „individual“ / „single character“. Sporné odmietnutie: „cannot be accessed from other classes“ / „can be accessed from within the class“. Tesne ponechané: „set to zero“ / „initialized to zero“ (MiniLM 0,847; prah 0,84 by odmietol aj dobré rozdelenie „range 255 (lightest)“ / „range 0 (darkest)“, 0,84). Testy: `tests/test_two_correct.py` (12 nových prípadov s dvojicami z behu 6 a generovania 7), všetkých 443 testov prechádza, snapshot `c_memory` sa nezmenil. Zostáva: jeden beh na Groq (beh na serveri FIIT je generovanie 7).

**Úprava promptu (2. 12. 2026, necommitnuté):** príčina zlých dvojíc bolo vynútené delenie: v generovaní 8 pochádzalo všetkých 18 odmietnutí z odpovedí s jedným faktom a 4 z 12 ponechaných dvojíc boli rozseknuté vety („The binary search terminates“ / „and returns -1.“). Nový prompt pri `[TWO CORRECT]`: LLM najprv rozhodne, či odpoveď obsahuje dva rôzne fakty; ak nie, napíše 3 nesprávne možnosti ako pri ostatných LO (4 možnosti, 1 správna). Pravidlá: dve úplné samostatné vety, nikdy jedna veta rozseknutá na dve, nie ten istý fakt inými slovami, nie iba opakovanie otázky, žiadny odkaz na druhú možnosť; s príkladmi zlých a dobrého delenia z behov 6–8. Kontroly 1–3 ostávajú ako poistka. Kazeta testov nahraná znova na Groq (19 skutočných volaní), snapshot `c_memory`: dvojice s dvoma správnymi 4 → 2 (zmizlo preformulovanie „provides access to the value“ / „dereferences the pointer“), 444 testov prechádza.

**Výsledok (generovanie 9, FIIT, rovnaké skrátené Think Java):** 36 LO určených na dve správne možnosti, 30 LLM odmietol rozdeliť alebo neprešli (4 možnosti), 1 odmietnutý kontrolou (3 možnosti), ponechaných 5, žiadny bez možností. Ponechané dvojice: 0 rozseknutých viet, 0 opakovaní otázky, 4 dobré rozdelenia (napr. „A standard deck contains four suits.“ / „… 13 ranks.“) a 1 sporná („Each element is a memory address pointing to the object.“ / „Each element is a reference to the object.“, MiniLM 0,74). Otázok s dvoma správnymi možnosťami je menej (cca 5 % otázok `choice` namiesto cca 12 %), ale sú skutočné.

Akceptačné kritériá:

- testy s falošnou odpoveďou LLM: preformulované správne možnosti (aj synonymá) → jedna správna možnosť; dve rôzne časti odpovede ostanú dve správne,
- na otázkach z behu 6 (bez LLM): z 79 podozrivých dvojíc sa odmietne väčšina, dobré rozdelenia (napr. „BigInteger can represent arbitrarily large integers.“ / „Its capacity is limited only by memory and processing speed.“) ostanú; výsledok ručne skontrolovaný na vzorke,
- snapshot `c_memory` sa nemení, alebo sa zmena skontroluje s autorom,
- jeden beh na Groq aj jeden na serveri FIIT: podiel otázok s dvoma správnymi možnosťami a počet zachytených preformulovaní.

---

## Poznámky

- **Dve nápovedy** sú vedomý rozdiel oproti Mlynčeku A, ktorý má po požiadavke tímu iba nápovedu so zdrojom. Ak tím bude chcieť rovnaké správanie, druhá nápoveda sa dá vypnúť (`questions.hints = 1`).
- **Skutočné volania LLM (Groq)** pribudnú pri novej nahrávke testov (úlohy 1 a 2) a pri meraní kvality (úlohy 1 a 6). Pred každým takým behom treba odhadnúť počet volaní.
