---
title: SQLSmith
emoji: 🛡️
colorFrom: indigo
colorTo: gray
sdk: docker
app_port: 8077
pinned: false
license: mit
short_description: Text-to-SQL behind a two-gate, read-only SQL gateway
---

# SQLSmith: public demo

Ask questions in plain English as one of several synthetic users. SQLSmith turns the question
into SQL, checks it against two independent gates (an SQL policy and a read-only,
column-authorised SQLite connection), and only then runs it.

- **Mock model.** This demo uses a deterministic rule-based generator, including deliberately
  hostile rules, so the safety gates have something to stop. The gateway is identical for the
  fine-tuned Qwen2.5-Coder model, which needs a GPU and is not hosted here.
- **Synthetic data only.** The tenants, tables and API keys are generated when the Space starts
  and disappear when it restarts.
- **Research only (PRODUCTION_NO_GO).**

Source, docs and evaluation: https://github.com/Prajwaln08/SQLSmith (MIT licence).
This Space is deployed automatically from that repository; changes made here are overwritten.
