# Plan rozwoju AI RAG

Ostatnia aktualizacja: 2026-07-20

## 1. Cel

Rozwinąć `ai-rag-backend` jako wyspecjalizowany, bezpieczny backend do prywatnej
bazy wiedzy, współpracujący z istniejącym frontendem:

`/home/patryk/general-project/ai-rag-frontend`

Produkt ma umożliwiać:

- przesyłanie i indeksowanie dokumentów,
- śledzenie statusu indeksowania,
- wyszukiwanie hybrydowe w dokumentach,
- rozmowę opartą wyłącznie na znalezionych źródłach,
- prezentowanie cytatów, stron i metadanych źródeł,
- lokalne działanie bez AWS Bedrock,
- opcjonalne użycie zewnętrznego modelu przez jeden wspólny interfejs.

## 2. Zakres

### W zakresie

- backend RAG w Pythonie,
- istniejący frontend Next.js,
- PostgreSQL z pgvector,
- Redis i kolejka RQ,
- MCP do udostępniania wyszukiwania modelowi,
- REST API do zarządzania dokumentami i zadaniami,
- OCR i przetwarzanie dokumentów,
- uwierzytelnione połączenie frontend-backend,
- testy, monitoring i bezpieczny deployment.

### Poza zakresem

- notatki,
- zadania,
- kalendarz,
- e-mail,
- web search i deep research,
- galeria obrazów,
- STT/TTS,
- funkcje ogólnego workspace'u podobnego do Odysseusa,
- budowanie nowego frontendu.

## 3. Kluczowa decyzja architektoniczna: usunięcie Bedrocka

Obecnie model Bedrock jest wywoływany w dwóch miejscach:

1. frontend prowadzi rozmowę i wybiera narzędzie MCP,
2. backend po wykonaniu retrievalu ponownie wywołuje Bedrock, aby wygenerować
   gotową odpowiedź.

Powoduje to podwójny koszt, większe opóźnienie i zbędne związanie obu aplikacji
z AWS.

### Docelowy podział odpowiedzialności

Frontend:

- uwierzytelnia użytkownika,
- przechowuje i przesyła historię rozmowy,
- wywołuje dokładnie jeden model LLM,
- udostępnia modelowi narzędzie MCP `search_knowledge`,
- składa końcową odpowiedź na podstawie fragmentów zwróconych przez backend.

Backend:

- przyjmuje dokumenty,
- wykonuje OCR, chunkowanie i embedding,
- zapisuje dane w pgvector i Redis,
- wykonuje retrieval, BM25, fusion i reranking,
- zwraca fragmenty oraz źródła,
- nie wywołuje modelu generującego odpowiedź.

```text
Użytkownik
    |
    v
ai-rag-frontend
    |-- auth i historia rozmowy
    |-- jeden LLM: Ollama albo provider chmurowy
    |
    +-- MCP search_knowledge(query)
            |
            v
ai-rag-backend
    |-- vector search + BM25 + fusion + reranker
    |
    +-- fragmenty, strony, score i źródła
```

Wejściowy kontrakt MCP pozostaje stabilny:

```text
search_knowledge(query: str)
```

Zmienia się wynik: zamiast wygenerowanej odpowiedzi backend zwraca
ustrukturyzowane dowody potrzebne frontendowemu LLM.

## 4. Zamiennik Bedrocka

### Rekomendowany wariant domyślny: Ollama

Ollama działa lokalnie i udostępnia API zgodne z OpenAI:

```env
LLM_PROVIDER="openai-compatible"
LLM_BASE_URL="http://localhost:11434/v1"
LLM_API_KEY="ollama"
LLM_MODEL="qwen3.5:9b"
```

Model należy dobrać do sprzętu i potwierdzić testami jakości:

- słabszy sprzęt: `qwen3.5:4b`,
- sensowny punkt startowy: `qwen3.5:9b`,
- więcej pamięci i wyższa jakość: `qwen3.5:27b`,
- alternatywa do przetestowania: `gpt-oss:20b`.

Najważniejszym kryterium jest niezawodne tool calling, ponieważ model musi
wywoływać `search_knowledge`.

Zalety Ollamy:

- brak opłat za tokeny,
- dokumenty i prompty nie opuszczają maszyny,
- brak zależności od AWS,
- streaming i tool calling,
- prosty rozwój lokalny.

Wady:

- jakość i szybkość zależą od sprzętu,
- model zajmuje RAM/VRAM,
- trzeba samodzielnie utrzymywać runtime i modele.

### Opcjonalny wariant chmurowy

Frontend powinien obsługiwać dowolny provider zgodny z OpenAI przez:

```env
LLM_PROVIDER="openai-compatible"
LLM_BASE_URL="https://provider.example/v1"
LLM_API_KEY="..."
LLM_MODEL="..."
```

Pozwala to bez zmian w logice aplikacji użyć m.in. hostowanego vLLM, LM Studio,
OpenAI-compatible gateway albo innej usługi oferującej streaming i tool calling.

Frontend ma już zależność `@ai-sdk/openai`. Dla aktualnego OpenAI API można
rozważyć model kosztowy, np. `gpt-5.6-luna`, lub wariant zbalansowany
`gpt-5.6-terra`. Nie powinny one być jednak wpisane na stałe w architekturę.

### Embeddingi

Utrata dostępu do Bedrocka nie wpływa na obecne embeddingi. `BAAI/bge-m3`
uruchamiany jest lokalnie przez Hugging Face i może pozostać bez zmian.

Zmiana modelu embeddingowego jest osobnym zadaniem i zawsze wymaga pełnego
reindeksowania dokumentów.

## 5. Faza 0 — naprawienie uruchamiania

- [ ] Ujednolicić `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD` i adresy
      używane przez MCP oraz worker.
- [ ] Dodać brakujący `WORKER_DATABASE_URL` albo generować oba DSN-y z jednego
      zestawu zmiennych.
- [ ] Usunąć nieużywane zmienne z `env-example` albo dodać ich obsługę.
- [ ] Ujednolicić port PostgreSQL: host `5433`, kontener `5432`.
- [ ] Dodać healthchecki dla PostgreSQL, Redis, MCP i workera.
- [ ] Uzależnić start MCP/workera od gotowości zależności.
- [ ] Dodać współdzielony wolumen cache modeli Hugging Face.
- [ ] Dodać rzeczywisty plik `LICENSE`.
- [ ] Zaktualizować `AGENTS.md` oraz README do faktycznej struktury `src/` i
      transportu MCP SSE.

### Kryterium ukończenia

Świeża kopia repozytorium uruchamia się zgodnie z README po:

```bash
cp env-example .env
docker compose up -d --build
```

Wszystkie wymagane kontenery przechodzą healthcheck.

## 6. Faza 1 — retrieval bez LLM w backendzie

- [ ] Usunąć `BedrockConverse` z backendowego query engine.
- [ ] Wydzielić `RetrievalService` odpowiedzialny za:
  - vector retrieval,
  - BM25,
  - fusion wyników,
  - reranking,
  - filtrowanie metadanych.
- [ ] Zachować sygnaturę wejściową `search_knowledge(query: str)`.
- [ ] Zwracać wynik strukturalny:

```json
{
  "query": "pytanie użytkownika",
  "results": [
    {
      "document_id": "doc-id",
      "file_name": "umowa.pdf",
      "page": 4,
      "text": "fragment dokumentu",
      "score": 0.91,
      "headings": ["Rozdział 2"]
    }
  ]
}
```

- [ ] Zwracać kontrolowany błąd, gdy baza jest niedostępna.
- [ ] Nie przekazywać klientowi surowych wyjątków ani danych połączenia.
- [ ] Ograniczyć maksymalną długość query i liczbę zwracanych fragmentów.
- [ ] Dodać minimalny próg jakości wyniku.

### Kryterium ukończenia

Backend uruchamia się bez jakichkolwiek poświadczeń AWS, a MCP zwraca trafne
fragmenty i źródła bez generowania końcowej odpowiedzi.

## 7. Faza 2 — jeden konfigurowalny LLM we frontendzie

Zmiany dotyczą repozytorium:

`/home/patryk/general-project/ai-rag-frontend`

- [ ] Zastąpić `getRagModel()` fabryką providera.
- [ ] Dodać konfigurację:

```env
LLM_PROVIDER="openai-compatible"
LLM_BASE_URL="http://localhost:11434/v1"
LLM_API_KEY="ollama"
LLM_MODEL="qwen3.5:9b"
```

- [ ] Dodać provider `@ai-sdk/openai-compatible` albo zweryfikowany provider
      Ollamy dla Vercel AI SDK.
- [ ] Zachować streaming odpowiedzi.
- [ ] Zachować MCP SSE oraz `search_knowledge`.
- [ ] Zaktualizować prompt tak, aby model:
  - zawsze używał znalezionych fragmentów dla pytań o dokumenty,
  - wskazywał źródła,
  - nie wymyślał informacji, gdy retrieval nic nie zwróci,
  - odpowiadał w języku użytkownika.
- [ ] Usunąć zmienne AWS i `RAG_BEDROCK_MODEL_ID` po zakończonej migracji.
- [ ] Usunąć `@ai-sdk/amazon-bedrock`, gdy nie będzie już używany.
- [ ] Dodać test modelu, który sprawdza rzeczywiste wywołanie narzędzia MCP.

### Kryterium ukończenia

Chat działa z lokalną Ollamą, wykonuje dokładnie jedno wywołanie LLM na krok i
potrafi użyć `search_knowledge`.

## 8. Faza 3 — REST API dokumentów i zadań

MCP pozostaje interfejsem dla modelu. REST API służy frontendowi i administracji.

- [ ] Utworzyć właściwą aplikację FastAPI.
- [ ] Zamontować istniejący serwer MCP bez zmiany ścieżki używanej przez frontend.
- [ ] Dodać:

```text
GET    /health
GET    /ready
POST   /v1/documents
GET    /v1/documents
GET    /v1/documents/{document_id}
DELETE /v1/documents/{document_id}
POST   /v1/documents/{document_id}/reindex
GET    /v1/jobs/{job_id}
```

- [ ] Upload ma zapisywać plik i dodawać zadanie do RQ, a nie wykonywać OCR w
      request handlerze.
- [ ] Walidować MIME type, rozszerzenie i maksymalny rozmiar pliku.
- [ ] Nie pozwalać klientowi podawać dowolnej ścieżki filesystemu.
- [ ] Zwracać stabilne schematy Pydantic i kody błędów.
- [ ] Podłączyć panel uploadu istniejącego frontendu do REST API.

### Kryterium ukończenia

Użytkownik może przesłać PDF we frontendzie, obserwować jego status, wyszukać
treść po zakończeniu zadania i usunąć dokument bez resetowania całej bazy.

## 9. Faza 4 — poprawny cykl życia dokumentów

- [ ] Dodać tabelę manifestu dokumentów:
  - `document_id`,
  - właściciel/tenant,
  - oryginalna nazwa,
  - bezpieczna ścieżka storage,
  - SHA-256,
  - status,
  - liczba chunków,
  - błąd,
  - daty utworzenia i aktualizacji.
- [ ] Identyfikować dokument po zawartości, a nie tylko po ścieżce.
- [ ] Nie indeksować ponownie niezmienionego dokumentu.
- [ ] Przy zmianie dokumentu usuwać jego stare chunki.
- [ ] Przy usunięciu dokumentu usuwać dane z pgvector i Redis.
- [ ] Zapewnić spójność zapisu pgvector/Redis albo procedurę kompensującą.
- [ ] Dodać retry i rejestrowanie trwałych błędów.
- [ ] Wysyłać sygnał invalidacji query engine po zakończeniu ingestowania.
- [ ] Usunąć konieczność ręcznego restartowania MCP.

## 10. Faza 5 — auth i izolacja danych

Frontend pozostaje właścicielem sesji użytkownika przez Better Auth.

- [ ] Przeglądarka nie może komunikować się bezpośrednio z prywatnym backendem.
- [ ] Połączenia frontend-backend zabezpieczyć wewnętrznym kluczem lub podpisanym,
      krótkotrwałym tokenem.
- [ ] Przekazywać zweryfikowane `user_id`/`tenant_id`.
- [ ] Zapisywać właściciela przy każdym dokumencie i chunku.
- [ ] Wymuszać filtr właściciela podczas każdego wyszukiwania i usuwania.
- [ ] Nie ufać `user_id` przesłanemu bez podpisu przez klienta.
- [ ] Dodać rate limiting i audyt operacji na dokumentach.
- [ ] Domyślnie bindować PostgreSQL i Redis wyłącznie do `127.0.0.1` albo wcale
      nie publikować ich portów w produkcji.

Jeśli aplikacja ma pozostać wyłącznie jednoosobowa, nadal należy zabezpieczyć
backend połączeniem server-to-server i nie wystawiać Redisa/PostgreSQL publicznie.

## 11. Faza 6 — testy i CI

- [ ] Utworzyć katalog `tests/`.
- [ ] Testować konfigurację i generowanie DSN.
- [ ] Testować parser PDF i fallback chunkera.
- [ ] Testować zapis, aktualizację i usuwanie dokumentu.
- [ ] Testować kolejkę i statusy zadań.
- [ ] Testować vector + BM25 + fusion + reranking.
- [ ] Dodać znany mały zestaw dokumentów do smoke testu jakości.
- [ ] Testować schemat MCP i REST API.
- [ ] Testować izolację dwóch użytkowników.
- [ ] Dodać integrację frontend-backend do testów end-to-end.
- [ ] Uruchamiać w CI:

```text
ruff
mypy
pytest
docker build
docker compose smoke test
frontend lint
frontend typecheck
frontend build
chat/MCP e2e
```

## 12. Faza 7 — obserwowalność i utrzymanie

- [ ] Zastąpić `print()` strukturalnym loggingiem.
- [ ] Dodać `request_id`, `job_id`, `document_id` i czas wykonania.
- [ ] Dodać metryki:
  - długość kolejki,
  - czas OCR,
  - czas embeddingu,
  - czas retrievalu i rerankingu,
  - liczba błędów,
  - liczba znalezionych fragmentów.
- [ ] Dodać time-outy i kontrolowane retry dla usług zewnętrznych.
- [ ] Dodać backup/restore PostgreSQL i Redis.
- [ ] Dodać politykę retencji plików i nieudanych zadań.
- [ ] Dodać migracje schematu bazy.
- [ ] Udokumentować deployment produkcyjny i aktualizację modeli.

## 13. Faza 8 — jakość RAG

- [ ] Przygotować zestaw pytań i oczekiwanych źródeł.
- [ ] Mierzyć retrieval recall@k i trafność końcowych odpowiedzi.
- [ ] Porównać parametry:
  - wielkość i overlap chunków,
  - `RETRIEVAL_TOP_K`,
  - `RERANKING_TOP_N`,
  - progi score,
  - modele rerankujące.
- [ ] Zachować metadane strony i nagłówków z Docling.
- [ ] Wymagać cytowania konkretnych fragmentów.
- [ ] Dodać wykrywanie odpowiedzi niepodpartej źródłami.
- [ ] Dopiero po benchmarku zdecydować, czy `BAAI/bge-m3` wymaga zmiany.
- [ ] Później opcjonalnie dodać TXT, Markdown, CSV, DOCX i HTML.

## 14. Kolejność realizacji

1. Naprawić Compose i konfigurację bazy.
2. Usunąć generowanie Bedrock z backendu.
3. Uruchomić frontend z Ollamą i jednym LLM.
4. Dodać test integracyjny chat → MCP → retrieval.
5. Dodać REST API uploadu i statusu zadań.
6. Dodać prawidłowe aktualizowanie i usuwanie dokumentów.
7. Dodać auth server-to-server oraz izolację użytkowników.
8. Rozbudować testy, CI i monitoring.
9. Optymalizować jakość RAG na podstawie pomiarów.

## 15. Definicja pierwszego stabilnego wydania

Pierwsze stabilne wydanie jest gotowe, gdy:

- Bedrock i poświadczenia AWS nie są potrzebne,
- chat działa z Ollamą,
- model wywołuje MCP i odpowiada na podstawie źródeł,
- dokument można przesłać, zaktualizować i usunąć,
- frontend pokazuje status ingestowania,
- odpowiedzi zawierają plik, stronę i cytowany fragment,
- dane użytkowników są od siebie odizolowane,
- wszystkie usługi mają healthchecki,
- backend i frontend przechodzą testy CI,
- świeża instalacja działa zgodnie z README.

## 16. Źródła techniczne

- Ollama OpenAI compatibility:
  https://docs.ollama.com/api/openai-compatibility
- Ollama model library:
  https://ollama.com/library
- Vercel AI SDK OpenAI-compatible providers:
  https://ai-sdk.dev/providers/openai-compatible-providers
- Vercel AI SDK Ollama providers:
  https://ai-sdk.dev/providers/community-providers/ollama
- OpenAI model guidance:
  https://developers.openai.com/api/docs/guides/latest-model

