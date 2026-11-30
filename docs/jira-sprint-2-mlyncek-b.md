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
| 11 | Školský LLM server FIIT ako voliteľný poskytovateľ, hodnotenie modelmi rôznych poskytovateľov | High | 1,5 | – |
| 12 | Ochrana pred zdegenerovanou odpoveďou modelu | Medium | 0,5–1 | 11 |
| 13 | Porovnanie kvality: Groq vs. model FIIT, hodnotenie naprieč poskytovateľmi | Medium | 1 | 11, 12 |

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

## 11. Školský LLM server FIIT ako voliteľný poskytovateľ, hodnotenie modelmi rôznych poskytovateľov

Groq ostáva predvolený poskytovateľ. Pribudne možnosť použiť školský server FIIT (`https://llm.fiiture.sk`, Open WebUI s rozhraním kompatibilným s OpenAI, bez nákladov pre študentov) a hlavne miešať poskytovateľov: dnes B posiela všetky modely jednému poskytovateľovi, takže hodnotenie dvoma modelmi rôznych poskytovateľov nejde.

Stav servera 30. 11. 2026 (overené vlastným kľúčom): API je na `https://llm.fiiture.sk/api` (`/models`, `/chat/completions`), dostupné modely `nvidia/Gemma-4-26B-A4B-NVFP4` (všeobecný) a `cyankiwi/Qwen3-Coder-30B-A3B-Instruct-AWQ-4bit` (na kód). Krátka skúšobná otázka (malloc v C, odpoveď v JSON): oba modely odpovedali správne a platným JSON, každý za cca 0,2 s (7 a 19 výstupných tokenov; skutočné volania pipeline sú oveľa dlhšie). Ktoré modely sú aktívne, určuje administrátor, preto sa zoznam môže meniť.

Návrh: pomenovaní ďalší poskytovatelia v nastaveniach (`LOGEN_PROVIDERS=fiit`, `LOGEN_PROVIDER_FIIT_BASE_URL`, `LOGEN_PROVIDER_FIIT_API_KEY`). Model sa pošle danému poskytovateľovi, ak jeho názov končí `@<meno>` (napr. `nvidia/Gemma-4-26B-A4B-NVFP4@fiit`), inak ide predvolenému ako dnes. Platí pre generovanie aj pre každý hodnotiaci model zvlášť (`LOGEN_LLM_MODEL_EVAL=openai/gpt-oss-120b,nvidia/Gemma-4-26B-A4B-NVFP4@fiit`). K tomu limit času na jedno volanie (`LOGEN_LLM_TIMEOUT_S`) a limit výstupu (`LOGEN_LLM_MAX_TOKENS`), lebo dnes sa neposiela ani jedno a pomalší zdieľaný server môže volanie držať minúty. Report a `/v1/info` uvádzajú použité modely aj s poskytovateľom.

Akceptačné kritériá:

- bez nových nastavení sa správanie nemení (rovnaké prompty, snapshot `c_memory` sa nemení),
- testy s falošnými poskytovateľmi: generovanie u jedného, hodnotenie u dvoch rôznych; neznámy `@meno` → chyba konfigurácie pri štarte, nie až v úlohe,
- model, ktorý administrátor FIIT práve vypol (`404` / model not found), dá zrozumiteľnú chybu konfigurácie (`LLMConfigError`) s menom modelu a poskytovateľa,
- kľúče sa nikde nevypíšu (log, report, `/v1/info`),
- jedna malá skutočná úloha (`c_memory`) prejde celá na serveri FIIT a jedna s hodnotením naprieč (Groq + FIIT),
- README, `.env.example` a návod `MLYNCEK-B-SETUP.md` opisujú nastavenie.

## 12. Ochrana pred zdegenerovanou odpoveďou modelu

Mlynček A zistil, že model Gemma na serveri FIIT sa občas zasekne a píše iba medzery a nové riadky až po limit výstupu (desaťtisíce tokenov, minúty na volanie). B by takú odpoveď čakal do konca a potom ju zahodil ako neplatný JSON.

Vlastné riešenie B v `llm/service.py`: odpoveď s veľmi dlhým behom bielych znakov (nastaviteľný limit) sa považuje za neúspešný pokus a volanie sa zopakuje podľa bežných pravidiel. Pri serveri, ktorý to podporuje, sa odpoveď číta priebežne (stream) a preruší sa hneď, nie až na limite. Kód Mlynčeka A sa nepreberá.

Akceptačné kritériá:

- test s falošnou odpoveďou plnou medzier: pokus sa zopakuje, po vyčerpaní pokusov `LLMError` ako pri inej chybe,
- bežné odpovede (aj s odsadeným JSON) sa nezmenia, snapshot sa nemení,
- pri streame sa zdegenerovaná odpoveď preruší skôr ako na limite tokenov (test s falošným streamom).

## 13. Porovnanie kvality: Groq vs. model FIIT, hodnotenie naprieč poskytovateľmi

Pre tím aj bakalársku prácu: ako sa mení kvalita, keď generuje model FIIT namiesto modelu na Groq, a ako ju hodnotia modely rôznych poskytovateľov. Dokument `Testing_text.pdf`, rovnaké nastavenia ako pri baseline.

Behy (každý dvakrát): (a) generovanie Groq, hodnotenie Groq + FIIT; (b) generovanie Gemma (FIIT), hodnotenie Groq + FIIT; (c) iba FIIT bez nákladov: generovanie Gemma, hodnotenie Gemma + Qwen3-Coder. Pri behoch b a c hodnotí Gemma aj vlastné otázky, čo treba pri výklade výsledkov uviesť. Voliteľne (d): generovanie Qwen3-Coder na programátorskom materiáli (napr. `c_memory`, kniha o C), či dáva lepšie otázky ku kódu ako Gemma. Pred behmi odhad počtu volaní a nákladov na Groq (časť na FIIT je bez nákladov).

Akceptačné kritériá:

- výsledky (podiel LO, ktoré prejdú filtrom, faithfulness podľa hodnotiaceho modelu, čas, počet volaní, chyby) zapísané v `baseline-quality.md` v novej časti,
- porovnanie s cieľmi baseline (pass ≥ 93,6 %, faithfulness `gpt-oss-120b` ≥ 4,31) a odporúčanie, či je server FIIT použiteľný ako hlavný alebo iba záložný.

---

## Poznámky

- **Dve nápovedy** sú vedomý rozdiel oproti Mlynčeku A, ktorý má po požiadavke tímu iba nápovedu so zdrojom. Ak tím bude chcieť rovnaké správanie, druhá nápoveda sa dá vypnúť (`questions.hints = 1`).
- **Skutočné volania LLM (Groq)** pribudnú pri novej nahrávke testov (úlohy 1 a 2) a pri meraní kvality (úlohy 1 a 6). Pred každým takým behom treba odhadnúť počet volaní.
