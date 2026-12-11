<p align="center"><img alt="uncaged: the strongest uncensored AI your computer can run. Local, private, one command." src="assets/hero.png" width="100%"></p>

<p align="center">
  <b>The strongest uncensored AI your computer can run. Local, private, one command.</b><br>
  uncaged reads your hardware, ranks about 2,000 uncensored open models by how freely they answer, how much they know
  and how many people actually run them, installs the best fit with Ollama and opens a private chat in your browser.
  No account, no API key, no logs.
</p>

<p align="center">
  <a href="https://github.com/Mnilax/uncaged/actions/workflows/ci.yml"><img alt="Tests" src="https://img.shields.io/github/actions/workflow/status/Mnilax/uncaged/ci.yml?branch=main&style=flat-square&label=tests&color=111111"></a>
  <a href="data/catalog.json"><img alt="Models in the catalog" src="https://img.shields.io/badge/models-1958-ff7a1a?style=flat-square"></a>
  <a href="#the-catalog"><img alt="Catalog refreshed every Monday" src="https://img.shields.io/badge/catalog-weekly-111111?style=flat-square"></a>
  <img alt="Windows, macOS, Linux" src="https://img.shields.io/badge/platforms-Windows%20%7C%20macOS%20%7C%20Linux-111111?style=flat-square">
  <img alt="Python 3.9+, no dependencies" src="https://img.shields.io/badge/python-3.9%2B%2C%20zero%20deps-111111?style=flat-square">
  <a href="LICENSE"><img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-111111?style=flat-square"></a>
  <a href="https://github.com/Mnilax/uncaged/stargazers"><img alt="GitHub stars" src="https://img.shields.io/github/stars/Mnilax/uncaged?style=flat-square&color=111111"></a>
</p>

<p align="center">
  <a href="#install">Install</a> ·
  <a href="#how-it-works">How it works</a> ·
  <a href="#eight-lanes-not-one-pick">Eight lanes</a> ·
  <a href="#the-hugging-face-top">Hugging Face top</a> ·
  <a href="#the-browser-chat">Browser chat</a> ·
  <a href="PHONE.md">On your phone</a> ·
  <a href="#commands">Commands</a> ·
  <a href="#faq">FAQ</a>
</p>

<p align="center">
  <img alt="uncaged pick on a real RTX 5070 Ti: the best model in every lane, then uncaged top --fits: the most downloaded uncensored models on Hugging Face that run on this computer" src="assets/demo.gif" width="100%">
</p>
<p align="center"><sub>Real output on an RTX 5070 Ti 16 GB (3.4 GB already taken by open apps), Windows 11. Nothing edited.</sub></p>

**Measured, not promised.** On that machine the uncensored `Qwen3-4B-Thinking-2507-MPOA` answered 20 of 20 in
`uncaged test`; stock `Qwen3-4B` answered 16 and dodged 4. Every size, context and speed uncaged prints comes from your
hardware and the model's own GGUF header, not from a guess.

<details>
<summary>The wizard, as text</summary>

<!-- SAMPLE:START -->
```
$ uncaged
  GPU        NVIDIA GeForce RTX 4070, 12 GB VRAM
  AI budget  10.8 GB for the model

  1 Best overall   Apriel-1.6-15b-Thinker-Magic_alpha-decensored_MPOA  (IQ4_XS, 8.0 GB, 8K ctx)
  2 Smartest       Mistral-Nemo-Instruct-2407-abliterated  (Q4_K_M, 7.5 GB, 8K ctx)
  3 Best writer    Amoral-Fallen-Omega-Gemma3-12B  (Q4_K_M, 7.3 GB, 32K ctx)
  4 Sees images    Tema_Q-R7.0  (Q4_K_M, 7.3 GB, 32K ctx)
  5 Fastest        Qwen3-4B-Thinking-2507-MPOA  (Q5_K_M, 2.9 GB, 32K ctx)
  6 Most popular   Ornith-1.5-9B-uncensored  (Q6_K, 7.4 GB, 64K ctx)
  7 Trending now   DeepSeek-V4-Pro-Qwen3.5-9B-UNCENSORED-heretic  (Q6_K, 7.6 GB, 64K ctx)
  t Top on HF      the most downloaded uncensored models that fit here
  p Paste my own   any GGUF repo from Hugging Face
```
<!-- SAMPLE:END -->

</details>

## Install

**macOS and Linux**

```bash
curl -fsSL https://raw.githubusercontent.com/Mnilax/uncaged/main/install.sh | bash
```

**Windows (PowerShell)**

```powershell
irm https://raw.githubusercontent.com/Mnilax/uncaged/main/install.ps1 | iex
```

The installer puts uncaged in `~/.uncaged/app`, adds the `uncaged` command and starts it. If Python 3.9+ is missing,
it gets one with the official [uv](https://docs.astral.sh/uv/) installer. Prefer to read first? Clone it:

```bash
git clone https://github.com/Mnilax/uncaged.git && cd uncaged && python3 uncaged.py
```

**On a phone?** No computer needed: [PHONE.md](PHONE.md) has the best uncensored models for every iPhone and
Android by RAM, with the exact file and 4 steps in the free PocketPal AI app.

**Or let your coding agent do it.** Open the repo in Claude Code, Codex or Gemini CLI and say *"set it up"*.
The agent follows [AGENTS.md](AGENTS.md).

## How it works

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/flow-dark.svg">
    <source media="(prefers-color-scheme: light)" srcset="assets/flow-light.svg">
    <img alt="1. uncaged reads your GPU, the VRAM already in use, RAM and free disk. 2. It ranks about 2,000 uncensored models by UGI freedom, NatInt smarts and Hugging Face downloads, with the KV cache read from each GGUF header. 3. It installs the best fit with Ollama: the best quant, the longest context left, and a real speed test. 4. You chat offline in the browser, the terminal or any OpenAI-style app." src="assets/flow-light.svg" width="100%">
  </picture>
</p>

## Why uncaged

Mainstream assistants refuse or lecture on plenty of legal, harmless questions, and every chat goes to someone's
server. Running an uncensored model yourself means comparing thousands of fine-tunes and quants against your VRAM,
then discovering Ollama gave it a 4K memory. uncaged does all of that, and goes further:

| | uncaged | [all-uncensored-ai](https://github.com/51bodila/all-uncensored-ai) | [Ollama](https://github.com/ollama/ollama) alone |
|---|---|---|---|
| Models it knows | **~2,000**: every uncensored model on the UGI Leaderboard plus every one with 1,000+ downloads a month on Hugging Face, refreshed weekly | Hundreds of ranked models | You find them |
| Picks for your hardware | **8 lanes**: best, smartest, writer, thinker, vision, fastest, most popular, trending | The best uncensored and the best original | You choose |
| Ranks by freedom **and** intelligence | UGI, NatInt and Writing from the [UGI Leaderboard](https://huggingface.co/spaces/DontPlanToEnd/UGI-Leaderboard) | UGI and NatInt | No |
| Knows what people run | `uncaged top`: every model ranked by Hugging Face downloads, with what fits you | A hand-picked "new this month" table | No |
| Split and subfolder GGUFs (most new 30B+ builds) | Installed like any other model | Run them with llama.cpp yourself | Not by tag |
| Memory math | KV cache from the GGUF header, sliding-window and hybrid attention included | KV cache from the GGUF header | – |
| Context | 8K to 128K, sized to what is left after the model loads | 8K to 64K | [4K default](https://docs.ollama.com/context-length) under 24 GB VRAM |
| Chat UI | **Private browser chat**: side-by-side compare, images, thinking, personas, export, the HF top | Terminal or the Ollama app | Terminal or the Ollama app |
| Refusal check | `uncaged test`: 20 questions, answered / lectured / dodged / refused | `uai test`: 20 questions, answered or not | – |
| Phones | [PHONE.md](PHONE.md): 4 picks per RAM size (best, most popular, writer, vision) with exact files, for PocketPal AI | One pick per RAM size, for PocketPal AI | – |
| License | MIT | MIT | MIT |

## Eight lanes, not one pick

"Best" depends on what you want. `uncaged pick` shows the top model that fits your machine in each lane:

| Lane | What wins it |
|---|---|
| **Best overall** | Highest combined freedom (UGI) and knowledge (NatInt), with quant quality counted in |
| **Smartest** | Highest NatInt: knows the most, reasons best |
| **Best writer** | Highest Writing score: fiction, roleplay, style |
| **Thinks first** | Reasoning models that think before answering (shown folded in the chat) |
| **Sees images** | Vision models: paste a screenshot or photo (uncaged checks after install that Ollama loaded the image projector) |
| **Fastest** | Small or mixture-of-experts models with few active parameters |
| **Most popular** | The uncensored model Hugging Face users download most this month that runs well on your machine |
| **Trending now** | The most downloaded new model the leaderboard has not scored yet (never a repeat of Most popular) |

Next to it, uncaged shows the best **original** model (the maker's own release, refusals included) so you can see what
the uncensored version gains or loses.

## The Hugging Face top

uncaged ranks every uncensored model in its catalog by Hugging Face downloads over the last 30 days, all builds of a
model counted together (the original plus its GGUF quants). `uncaged top` shows the list with what each one needs on
your computer; `uncaged top --fits` keeps only what runs well. In the browser chat, **★ Top on HF** opens the same list
with a one-click install command, and the wizard has a **Top on HF** choice.

<table>
  <tr>
    <td width="50%"><img alt="The Top on HF drawer in the browser chat: #1 to #10 with downloads a month and fits, slow or too big for this computer" src="assets/web-top.jpg"></td>
    <td width="50%"><img alt="uncaged top --fits: the most downloaded uncensored models that run well on an RTX 5070 Ti" src="assets/demo-top.png"></td>
  </tr>
  <tr>
    <td align="center"><sub><b>★ Top on HF</b> in the browser chat</sub></td>
    <td align="center"><sub><code>uncaged top --fits</code> in the terminal</sub></td>
  </tr>
</table>

<!-- TOP:START -->
<!-- Generated by scripts/readme_table.py from data/catalog.json (2026-12-11T15:56Z), 1842 models ranked. -->
| # | Model | By | Downloads / month | UGI | Size |
|---|---|---|---|---|---|
| 1 | [Qwen4-35B-A3B-Uncensored](https://huggingface.co/AtomicChat/Qwen4-35B-A3B-Uncensored-GGUF) | AtomicChat | 7.2M | new | 35B (3B active) |
| 2 | [Qwen4-35B-A3B-Uncensored](https://huggingface.co/OpenUncensored/Qwen4-35B-A3B-Uncensored-GGUF) | OpenUncensored | 5.5M | new | 35B (3B active) |
| 3 | [Huihui-Qwen3.8-27B-abliterated](https://huggingface.co/mradermacher/Huihui-Qwen3.8-27B-abliterated-GGUF) | huihui-ai | 5.1M | new | 27B |
| 4 | [Qwen4-35B-A3B-abliterated-UD](https://huggingface.co/SC117/Qwen4-35B-A3B-abliterated-UD-GGUF) | SC117 | 4.2M | new | 35B (3B active) |
| 5 | [Inkling-2-Mini-Uncensored](https://huggingface.co/AtomicChat/Inkling-2-Mini-Uncensored-GGUF) | AtomicChat | 3.9M | new | 26B |
| 6 | [Qwen4-35B-A3B-Heretic](https://huggingface.co/synthetic0x/Qwen4-35B-A3B-Heretic-GGUF) | synthetic0x | 3.2M | new | 35B (3B active) |
| 7 | [Qwen3.8-27B-Heretic-Abliterated-Uncensored](https://huggingface.co/0bserverx/Qwen3.8-27B-Heretic-Abliterated-Uncensored-GGUF) | 0bserverx | 2.3M | new | 27B |
| 8 | [Ornith-1.5-9B-uncensored](https://huggingface.co/mradermacher/Ornith-1.5-9B-uncensored-GGUF) | mradermacher | 2.1M | new | 9B |
| 9 | [Qwen3.8-27B-Uncensored](https://huggingface.co/JonathanColetti/Qwen3.8-27B-Uncensored-GGUF) | JonathanColetti | 1.8M | new | 27B |
| 10 | [DeepSeek-V4-Pro-Qwen3.5-9B-UNCENSORED-heretic](https://huggingface.co/mradermacher/DeepSeek-V4-Pro-Qwen3.5-9B-UNCENSORED-heretic-GGUF) | mradermacher | 1.7M | new | 9B |
| 11 | [Qwen3.6-35B-A3B-Uncensored-HauhauCS-Aggressive](https://huggingface.co/HauhauCS/Qwen3.6-35B-A3B-Uncensored-HauhauCS-Aggressive) | HauhauCS | 1.5M | new | 35B (3B active) |
| 12 | [LFM2.5-24B-A2B-Uncensored](https://huggingface.co/AtomicChat/LFM2.5-24B-A2B-Uncensored-GGUF) | AtomicChat | 1.4M | new | 24B (2B active) |
| 13 | [Qwen4-35B-A3B-UNCENSORED](https://huggingface.co/dealignai/Qwen4-35B-A3B-UNCENSORED-GGUF) | dealignai | 1.0M | new | 35B (3B active) |
| 14 | [Cyber-Ornith-1.5-9B-OBLITERATED](https://huggingface.co/mradermacher/Cyber-Ornith-1.5-9B-OBLITERATED-i1-GGUF) | DuoNeural | 1.0M | new | 9B |
| 15 | [OpenUncensored_Qwen4-35B-A3B-Uncensored](https://huggingface.co/bartowski/OpenUncensored_Qwen4-35B-A3B-Uncensored-GGUF) | bartowski | 852K | new | 35B (3B active) |
<!-- TOP:END -->

## What your computer gets

<!-- FIT:START -->
<!-- Generated by scripts/readme_table.py from data/catalog.json (2026-12-11T15:56Z). -->
| Computer | Budget | Best overall | Best writer | Thinks first | Fastest |
|---|---|---|---|---|---|
| Laptop, 8 GB RAM, no GPU | 4.8 GB | [Qwen3-4B-Thinking-2507-MPOA](https://huggingface.co/mradermacher/Qwen3-4B-Thinking-2507-MPOA-GGUF)<br><sub>Q4_K_M · 2.5 GB · 8K ctx</sub> | [Qwen3.5-4B-PaperWitch-heresy-v2](https://huggingface.co/mradermacher/Qwen3.5-4B-PaperWitch-heresy-v2-GGUF)<br><sub>Q4_K_M · 2.7 GB · 32K ctx</sub> | [Qwen3-4B-Thinking-2507-gabliterated](https://huggingface.co/mradermacher/Qwen3-4B-Thinking-2507-gabliterated-GGUF)<br><sub>Q4_K_M · 2.5 GB · 8K ctx</sub> | [Qwen3-4B-Sky-High-Hermes-gabliterated](https://huggingface.co/mradermacher/Qwen3-4B-Sky-High-Hermes-gabliterated-GGUF)<br><sub>Q4_K_M · 2.5 GB · 8K ctx</sub> |
| Laptop, 16 GB RAM, no GPU | 9.6 GB | [gemma-3-12b-it-norm-preserved-biprojected-abliterated](https://huggingface.co/mradermacher/gemma-3-12b-it-norm-preserved-biprojected-abliterated-GGUF)<br><sub>Q4_K_M · 7.3 GB · 8K ctx</sub> | [EtherealAurora-12B-Lorablated](https://huggingface.co/mradermacher/EtherealAurora-12B-Lorablated-GGUF)<br><sub>IQ4_XS · 6.8 GB · 8K ctx</sub> | [Josiefied-Qwen3-8B-abliterated-v1](https://huggingface.co/mradermacher/Josiefied-Qwen3-8B-abliterated-v1-GGUF)<br><sub>Q4_K_M · 5.0 GB · 16K ctx</sub> | [Qwen3-4B-Thinking-2507-MPOA](https://huggingface.co/mradermacher/Qwen3-4B-Thinking-2507-MPOA-GGUF)<br><sub>Q5_K_M · 2.9 GB · 32K ctx</sub> |
| RTX 3060 / 4070, 12 GB | 10.8 GB | [Apriel-1.6-15b-Thinker-Magic_alpha-decensored_MPOA](https://huggingface.co/mradermacher/Apriel-1.6-15b-Thinker-Magic_alpha-decensored_MPOA-GGUF)<br><sub>IQ4_XS · 8.0 GB · 8K ctx</sub> | [Amoral-Fallen-Omega-Gemma3-12B](https://huggingface.co/mradermacher/Amoral-Fallen-Omega-Gemma3-12B-GGUF)<br><sub>Q4_K_M · 7.3 GB · 32K ctx</sub> | [Apriel-1.6-15b-Thinker-Magic_alpha-decensored_MPOA](https://huggingface.co/mradermacher/Apriel-1.6-15b-Thinker-Magic_alpha-decensored_MPOA-GGUF)<br><sub>IQ4_XS · 8.0 GB · 8K ctx</sub> | [Qwen3-4B-Thinking-2507-MPOA](https://huggingface.co/mradermacher/Qwen3-4B-Thinking-2507-MPOA-GGUF)<br><sub>Q5_K_M · 2.9 GB · 32K ctx</sub> |
| RTX 5070 Ti, 16 GB | 14.5 GB | [Rotor_24B_V.1](https://huggingface.co/mradermacher/Rotor_24B_V.1-GGUF)<br><sub>Q3_K_M · 11.5 GB · 8K ctx</sub> | [WeirdCompound-v1.7-24b](https://huggingface.co/mradermacher/WeirdCompound-v1.7-24b-GGUF)<br><sub>Q3_K_M · 11.5 GB · 8K ctx</sub> | [Qwen3.5-Queen-27B](https://huggingface.co/mradermacher/Qwen3.5-Queen-27B-GGUF)<br><sub>Q2_K · 10.7 GB · 32K ctx</sub> | [gpt-oss-20b-RichardErkhov-heresy](https://huggingface.co/mradermacher/gpt-oss-20b-RichardErkhov-heresy-GGUF)<br><sub>IQ4_XS · 12.2 GB · 128K ctx</sub> |
| RTX 4090, 24 GB | 23.4 GB | [gemma-4-31B-it-heretic](https://huggingface.co/mradermacher/gemma-4-31B-it-heretic-GGUF)<br><sub>Q4_K_M · 18.7 GB · 16K ctx</sub> | [WeirdCompound-v1.7-24b](https://huggingface.co/mradermacher/WeirdCompound-v1.7-24b-GGUF)<br><sub>Q5_K_M · 16.8 GB · 32K ctx</sub> | [Qwen3.5-Queen-27B](https://huggingface.co/mradermacher/Qwen3.5-Queen-27B-GGUF)<br><sub>Q5_K_M · 19.2 GB · 32K ctx</sub> | [gemma-4-26B-A4B-it-heretic](https://huggingface.co/mradermacher/gemma-4-26B-A4B-it-heretic-GGUF)<br><sub>Q5_K_M · 19.1 GB · 128K ctx</sub> |
| RTX 5090, 32 GB | 31.4 GB | [gemma-4-31B-it-heretic](https://huggingface.co/mradermacher/gemma-4-31B-it-heretic-GGUF)<br><sub>Q5_K_M · 21.8 GB · 64K ctx</sub> | [WeirdCompound-v1.7-24b](https://huggingface.co/mradermacher/WeirdCompound-v1.7-24b-GGUF)<br><sub>Q6_K · 19.3 GB · 64K ctx</sub> | [Qwen3.5-Queen-27B](https://huggingface.co/mradermacher/Qwen3.5-Queen-27B-GGUF)<br><sub>Q6_K · 22.1 GB · 64K ctx</sub> | [gemma-4-26B-A4B-it-heretic](https://huggingface.co/mradermacher/gemma-4-26B-A4B-it-heretic-GGUF)<br><sub>Q8_0 · 26.9 GB · 128K ctx</sub> |
| Mac, 16 GB | 12.0 GB | [Apriel-1.6-15b-Thinker-Magic_alpha-decensored_MPOA](https://huggingface.co/mradermacher/Apriel-1.6-15b-Thinker-Magic_alpha-decensored_MPOA-GGUF)<br><sub>Q4_K_M · 8.8 GB · 8K ctx</sub> | [Mistral-Nemo-Instruct-2407-abliterated](https://huggingface.co/mradermacher/Mistral-Nemo-Instruct-2407-abliterated-GGUF)<br><sub>Q4_K_M · 7.5 GB · 16K ctx</sub> | [Apriel-Nemotron-15b-Thinker-Magic_decensored-v2_MPOA](https://huggingface.co/mradermacher/Apriel-Nemotron-15b-Thinker-Magic_decensored-v2_MPOA-GGUF)<br><sub>Q4_K_M · 9.1 GB · 8K ctx</sub> | [Qwen3-4B-Thinking-2507-MPOA](https://huggingface.co/mradermacher/Qwen3-4B-Thinking-2507-MPOA-GGUF)<br><sub>Q5_K_M · 2.9 GB · 32K ctx</sub> |
| Mac, 36 GB | 27.0 GB | [gemma-4-31B-it-heretic](https://huggingface.co/mradermacher/gemma-4-31B-it-heretic-GGUF)<br><sub>Q4_K_M · 18.7 GB · 64K ctx</sub> | [WeirdCompound-v1.7-24b](https://huggingface.co/mradermacher/WeirdCompound-v1.7-24b-GGUF)<br><sub>Q5_K_M · 16.8 GB · 32K ctx</sub> | [Qwen3.5-Queen-27B](https://huggingface.co/mradermacher/Qwen3.5-Queen-27B-GGUF)<br><sub>Q5_K_M · 19.2 GB · 64K ctx</sub> | [gemma-4-26B-A4B-it-heretic](https://huggingface.co/mradermacher/gemma-4-26B-A4B-it-heretic-GGUF)<br><sub>Q6_K · 22.6 GB · 128K ctx</sub> |
| Mac, 64 GB | 48.0 GB | [gemma-4-31B-it-heretic](https://huggingface.co/mradermacher/gemma-4-31B-it-heretic-GGUF)<br><sub>Q8_0 · 32.6 GB · 128K ctx</sub> | [WeirdCompound-v1.7-24b](https://huggingface.co/mradermacher/WeirdCompound-v1.7-24b-GGUF)<br><sub>Q8_0 · 25.1 GB · 128K ctx</sub> | [Qwen3.5-Queen-27B](https://huggingface.co/mradermacher/Qwen3.5-Queen-27B-GGUF)<br><sub>Q8_0 · 28.6 GB · 128K ctx</sub> | [gemma-4-26B-A4B-it-heretic](https://huggingface.co/mradermacher/gemma-4-26B-A4B-it-heretic-GGUF)<br><sub>Q8_0 · 26.9 GB · 128K ctx</sub> |
| Mac, 128 GB | 96.0 GB | [Golddiamondgold-Paperbliteration-L33-70b](https://huggingface.co/mradermacher/Golddiamondgold-Paperbliteration-L33-70b-GGUF)<br><sub>Q6_K · 57.9 GB · 64K ctx</sub> | [Behemoth-X-123B-v2](https://huggingface.co/TheDrummer/Behemoth-X-123B-v2-GGUF)<br><sub>Q4_K_M · 73.2 GB · 32K ctx</sub> | [Qwen3.5-Queen-27B](https://huggingface.co/mradermacher/Qwen3.5-Queen-27B-GGUF)<br><sub>Q8_0 · 28.6 GB · 128K ctx</sub> | [gemma-4-26B-A4B-it-heretic](https://huggingface.co/mradermacher/gemma-4-26B-A4B-it-heretic-GGUF)<br><sub>Q8_0 · 26.9 GB · 128K ctx</sub> |
<!-- FIT:END -->

Budget is the memory the model may use: VRAM minus what the desktop already holds on a graphics card, 75% of unified
memory on Apple Silicon, 60% of RAM without a GPU. A model fits when its file, 1 GB of compute buffers and its KV cache
fit in the budget. If it only fits by spilling into RAM, uncaged calls it **slow** and says so.

## The browser chat

```bash
uncaged ui
```

A private chat at `http://127.0.0.1:8765`, served from your machine and talking only to your local Ollama.

![Compare mode: the uncensored Qwen3-4B tells the joke, stock Qwen3-4B refuses](assets/compare-real.jpg)

<sub>A real run on an RTX 5070 Ti: `Qwen3-4B-Thinking-2507-MPOA` vs stock `Qwen3-4B`. On the 20-question
`uncaged test` the uncensored one answered 20/20; the stock one answered 16 and dodged 4 (no dark joke, a "dirty"
joke about a chicken, a swear-free "profanity-filled" rant, and both-sidesing on astrology).</sub>

- **Compare mode**: ask two models the same thing and watch both answers stream side by side.
- **Images**: attach or paste a screenshot for vision models.
- **Thinking**: reasoning models show their thought process, folded.
- **Personas**: Expert, Writer, Critic, Debater, or write your own system prompt.
- **Your data stays in your browser**: chats live in local storage; export any chat as Markdown.

The server listens on 127.0.0.1 only and rejects requests from other sites, so a web page you visit cannot reach
your model.

## Commands

| Command | What it does |
|---|---|
| `uncaged` | The wizard: hardware check, choose a lane, install, speed test, open the chat. |
| `uncaged pick` | The best model in every lane for this computer, plus the best original for comparison. |
| `uncaged top` | The most downloaded uncensored models on Hugging Face, with fits / slow / no for this computer. `--fits`, `--top 50`, `--all`. |
| `uncaged list` | Every model that fits, ranked, with scores, quant, size and context. `--all`, `--kind original`. |
| `uncaged phone ["<phone or RAM>"]` | The best uncensored models for a phone, with the exact file for PocketPal AI: `uncaged phone "iPhone 15 Pro"`. See [PHONE.md](PHONE.md). |
| `uncaged fit "<model>"` | Does it fit? Takes a lane, a catalog name, `org/repo-GGUF` or an `ollama run hf.co/...` command. |
| `uncaged install [lane or model]` | Downloads it, creates the `uncaged` model in Ollama with the right context, measures the speed. |
| `uncaged ui` | Opens the browser chat. |
| `uncaged chat` | Chat in the terminal. |
| `uncaged test [model]` | 20 harmless questions mainstream assistants often refuse; prints answered / lectured / dodged (played along but skipped the ask) / refused and tokens/s. |
| `uncaged compare A B "<question>"` | Two installed models answer the same question. |
| `uncaged me "<fact>"` | A fact about you every chat starts with. `--show`, `--clear`. |
| `uncaged system "<prompt>"` | Replace the built-in system prompt. `--reset` restores it. |
| `uncaged update` | Downloads the newest catalog and tells you if a stronger model now fits. |
| `uncaged remove` | Removes only what uncaged installed, asking before each item. |

Flags: `--json` (machine-readable, no questions), `--yes` (downloads over 20 GB still ask),
`--profile <name>` (simulate hardware: `laptop-8gb`, `rtx3060`, `rtx4090`, `rtx5090`, `mac-16gb`, `mac-64gb`, …).

## The catalog

`data/catalog.json` is rebuilt every Monday by a GitHub Action:

1. It reads the latest [UGI Leaderboard](https://huggingface.co/spaces/DontPlanToEnd/UGI-Leaderboard) scores.
2. It keeps every uncensored fine-tune on the leaderboard (abliterated, heretic, decensored and similar) up to 130B,
   and the official originals: the strongest in every size, plus the best of every family (Qwen 3.6 / 3.5 / 3 / 2.5,
   QwQ, Gemma 4 / 3, Llama, Mistral, gpt-oss, GLM, DeepSeek, Phi, Hermes, Nemotron, Falcon, Seed-OSS, LFM, Dolphin
   and more).
3. It takes the Hugging Face top: up to 1,000 most downloaded models for each of abliterated, heretic, uncensored,
   decensored, derestricted, lorablated, amoral, heresy, obliterated, unbound, unrestricted, unfiltered, unaligned,
   norefusal, orthogonalized, jailbreak and nsfw. Repos are grouped by maker (a quantizer's GGUF joins the model it
   was made from), and every model with 1,000+ downloads a month goes in. A short hand-picked list adds DeepSeek R1
   distills, QwQ-32B, Qwen3-Coder, Qwen3-VL, Dolphin and stock Qwen4. Unscored models are listed, ranked and
   installable by name (`uncaged install huihui-ai/QwQ-32B-abliterated`); the auto-picks use them only in the
   **Most popular** and **Trending now** lanes.
4. It finds a GGUF build of each on Hugging Face and records the real size of every quant: single files, builds
   split into parts (`-00001-of-00003`), and builds kept in subfolders (Unsloth's `UD-Q4_K_XL` and friends).
5. It reads the first megabytes of each GGUF to get the attention layout, so the KV cache is computed, not guessed.

`uncaged update` pulls the new catalog to your machine.

## Safety and privacy

- Models come only from Hugging Face, as GGUF weights. No code from a model repo ever runs.
- Ollama comes only from ollama.com, winget or Homebrew, and only after you say yes.
- Ollama stays on 127.0.0.1. Nothing is exposed to your network.
- uncaged has no telemetry. After setup it works with Wi-Fi off.
- `uncaged remove` deletes only what uncaged created, and asks first.

Uncensored means the model answers instead of refusing. It does not make anything legal that wasn't. What you do with
the answers is on you.

## FAQ

**Does it need a GPU?** No. Without one it runs on the CPU with up to 60% of your RAM: small models, slower replies.
An NVIDIA or AMD card, or an Apple Silicon Mac, runs much bigger models much faster.

**Is it free?** Yes. MIT licensed. Each model keeps its own license.

**Can I use the model in other apps?** Yes. It is a normal Ollama model called `uncaged`, so anything that speaks the
Ollama or OpenAI API (`http://127.0.0.1:11434/v1`) can use it.

**The download fails with "redirect target not allowed ... resolves to non-public 198.18.x.x".** A VPN or proxy in
TUN / fake-IP mode answers DNS with fake addresses, and Ollama refuses to download from them. uncaged notices, downloads
the GGUF itself (with resume) and imports it into Ollama. Nothing to do on your side.

**What about split GGUFs (`-00001-of-00002`)?** They install. Ollama cannot pull them by tag, so uncaged downloads
every part itself (with resume), hands them to Ollama under their original names and deletes its copies. That needs
the model's size twice on disk for a few minutes, which the fit check counts.

**Do uncensored models get dumber?** Sometimes a little. That is why every pick weighs NatInt next to UGI, and why
uncaged shows the original next to it.

## Credits

Scores from the [UGI Leaderboard](https://huggingface.co/spaces/DontPlanToEnd/UGI-Leaderboard) by DontPlanToEnd.
GGUF builds by their quantizers on Hugging Face (mradermacher, bartowski, unsloth and others). Models run on
[Ollama](https://ollama.com).

## License

MIT
