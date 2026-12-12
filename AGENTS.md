# AGENTS.md: setting up uncaged for someone

For coding agents (Claude Code, Codex, Gemini CLI, OpenCode, Cursor). The person gave you this repo and asked you
to set it up. The goal: the strongest uncensored open model their computer can run, served locally by Ollama,
plus the browser chat.

Talk to the person in short, plain sentences. They may never have used a terminal.

## Running the tool

From the repo root, standard library only, nothing to install:

| System | Prefix |
|---|---|
| macOS / Linux | `python3 uncaged.py` |
| Windows | `py -3 uncaged.py` (or `python uncaged.py`) |

Always add `--json` and read the result. Do not run it without a command: that is the interactive wizard and it waits
for keyboard input. Never use `--profile` for the real machine; it simulates hardware for tests.

## Flow

1. `uncaged detect --json`. Show the machine in one short block (OS, CPU, RAM, GPU and VRAM, free disk, budget).
   Use only the numbers in the JSON.
2. `uncaged pick --json`. Show each lane in one or two lines: `best`, `smart`, `writer`, `thinker`, `vision`, `fast`, `popular`, `trending`
   (lanes with nothing that fits are missing). For each: name, UGI, NatInt, quant, download size, context.
   Explain that `fast` estimates speed and `trending` ranks downloads without UGI scores.
   Also show `original` (the maker's own version) for comparison if present. Ask which one to install.
   If the person names their own model or pastes a Hugging Face link, run `uncaged fit "<what they pasted>" --json`
   and report `plan` (or `closest_fit` when it does not fit). Carry the original HF tag, `--quant` and `--ctx`
   through to installation. Include the exact `size_bytes` of the weights. Direct imports may add a projector.
3. Ask before installing, with the download size. If Ollama is missing, say the install also installs Ollama.
   Over 20 GB: ask a separate yes with the exact size, then set `UNCAGED_ALLOW_LARGE=1` for that one command.
4. `uncaged install <lane or id> --yes --json`. Downloads take minutes: use a long timeout or run it in the background,
   and do not start it twice.
5. Report `tokens_per_s`, `gpu_percent`, requested `ctx` and measured `loaded_ctx` when available. Then tell them:
   `uncaged ui` opens the private chat in the browser, `uncaged test` runs the 20-question refusal check,
   `uncaged remove` offers to remove verified model tags. Browser history and the app remain.

## Rules

- Never guess hardware, sizes or speeds. Report only what the commands return.
- Model files come only from huggingface.co (GGUF, no custom code). Ollama only from ollama.com, winget or Homebrew.
- Never change antivirus, firewall or other security settings. Keep Ollama on 127.0.0.1.
- Never delete the person's other models or files. Removing is `uncaged remove`, which asks first.
- Check the exit code. For code 3 report cancellation or the items kept during removal. A tag conflict
  requires a different `--name`. Never force an overwrite. Show the message and stop on failure.

## Other commands

- `uncaged top --json [--fits] [--top N]`: the most downloaded uncensored models on Hugging Face (`hf_rank`,
  `downloads` a month) with `plan` for this computer. Use it when the person asks what is popular.
- `uncaged phone "<phone or RAM>" --json`: the best models for a phone (`picks`: best, popular, writer, vision,
  each with `repo`, `file`, `size_gb`). Use it when the person wants it on their phone; the steps are in PHONE.md.
- `uncaged list --json [--kind uncensored|original] [--all]`: every model with fits / slow / no.
- `uncaged compare <A> <B> "<question>"`: two installed models answer the same question.
- `uncaged me "<fact>"`: a fact every chat starts with (`--show`, `--clear`).
- `uncaged system "<prompt>"`: replace the system prompt (`--reset` restores the default).
- `uncaged update`: validate and save the newest catalog, and check whether the best pick changed.
