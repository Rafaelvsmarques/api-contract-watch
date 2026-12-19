# API Contract Watch

Verifica mudanças potencialmente incompatíveis em contratos OpenAPI 3.x.

Compare API contracts offline: removed operations, newly required parameters and request fields, lost response guarantees, response statuses and simple type differences.

## Português

**Problema:** aplicações empresariais precisam de processos reproduzíveis e verificáveis; este laboratório é parte do portfólio de aprendizagem de Rafael Marques, sem dados reais ou alegação de implantação comercial.

**Arquitetura:** Entrada JSON → FastAPI/Pydantic → comparador de operações → relatório de achados. O analisador não resolve $ref, composições, restrições de valores, segurança, conteúdo não JSON, nem valida semântica OpenAPI integralmente. Um status sem incompatibilidades detectadas não é garantia.

### Executar localmente

Requer Python 3.12. Use um ambiente virtual e as dependências declaradas.

```sh
python -m venv .venv
# Linux/macOS: source .venv/bin/activate
# Windows PowerShell: .venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m uvicorn app:app --host 127.0.0.1 --port 8000
```

Abra http://127.0.0.1:8000 para a interface e /docs para Swagger/OpenAPI. Não faça deploy público sem adicionar autenticação, limites de requisição, segurança operacional e validação específica. Todos os casos são sintéticos.

### Testes

```sh
python -m unittest discover -s tests -v
```

Verificação local: 11 testes Python aprovados, incluindo contrato HTTP via TestClient. Dependências instaladas no ambiente de validação: FastAPI 0.141.1, Pydantic 2.13.4, httpx 0.28.1. O cliente de teste apresentou aviso de depreciação; não houve falhas. CI configurada para repetir os testes, não pressupõe aprovação até aparecer uma execução real.

## English

JSON → typed API → deterministic comparison → findings. No remote URL fetching. Complex schemas need manual review; security changes and deeper schema constraints are not fully covered.

Run the commands above; API endpoints: POST /api/compare: before and after OpenAPI documents. Try the synthetic default in the UI.

Reference: [API Contract Watch technical context](https://spec.openapis.org/oas/latest.html).

## Transparência / Attribution

Código e documentação produzidos com assistência de IA e validação automatizada. Protótipo educacional original, não produto de produção ou evidência de autoria independente; uso somente com dados sintéticos. [Security notes](SECURITY.md).


## Revisão incremental V5 — 19/12/2026

Mudanças em restrições de campos, requisitos de segurança, cabeçalhos e conteúdos não JSON passam a exigir revisão manual quando fora da análise de compatibilidade suportada. Isso reduz falsos negativos; a ferramenta continua sem validar toda a especificação. Regressões incluídas: 15 testes locais aprovados. A revisão é técnica e parcial; não representa certificação, auditoria de segurança integral ou autoria exclusivamente humana.
