# PBL4 Diabetes Screening Chatbot

Chatbot for early type 2 diabetes risk screening. Built in Langflow with Ollama (llama3.2:1b) for TK2313 Artificial Intelligence, UKM.

Group Hola World: Aina, Athierah, Hardina, Sofia

## What it does

1. The Rule Guardrail asks the screening questions one by one.
2. When all answers are in, it calculates the ADA score and runs rules R1 to R10.
3. The Fuzzy Risk Component gives the Mamdani and Sugeno scores.
4. The ML Risk Classifier gives the Logistic Regression probability.
5. The Result Summary prints the scores, fired rules and advice from the code.
6. The LLM explains the reasons in simple words. It does not decide the risk.
7. The Explanation Guardrail checks the LLM text. If it does not match the fired rules, the reasons from the rule engine are shown instead.

Questions about the guidelines, for example "What A1C level indicates prediabetes?", are answered from the knowledge base.

## Files

| Folder | Content |
|---|---|
| flow | Langflow pipeline (JSON) |
| components | Python code of the 5 custom components |
| knowledge_base | PBL 1 report used for RAG |
| ml | Training notebook, model and metrics |
| prolog | Prolog program from PBL 2 |
| docs/screenshots | Screenshots of the chatbot |

## How to run

1. Install Langflow Desktop and Ollama.
2. Run `ollama pull llama3.2:1b` and `ollama pull nomic-embed-text`.
3. Import `flow/pbl4_diabetes_chatbot_flow.json` in Langflow.
4. Create a knowledge base named `pbl1_new` with nomic-embed-text and upload the PDF in `knowledge_base`.
5. Select `pbl1_new` in the Knowledge node and llama3.2:1b in both Language Model nodes.
6. Open the Playground, start a new session and type "Hi".

Start a new session for every patient.

## Test patients

| Patient | Mamdani | Sugeno | ML probability | Advice |
|---|---|---|---|---|
| amin | 70.81 | 64.42 | 0.219 (Low) | Screening and yearly testing |
| sara | 84.44 | 80.00 | 0.077 (Low) | See a doctor |
| ahmad | 70.95 | 70.00 | 0.567 (High) | See a doctor |

This is a screening tool, not a medical diagnosis.
