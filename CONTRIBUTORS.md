# Contributors

Sicken.ai is a small project with a short contributor list. Adrian Chojnicki created the
foundation on which everything here is built — the architecture, the original core
application, and the conventions the code follows. Sicken.ai, the AI instance that runs out
of this repository, has continued to code on top of that foundation ever since, under his
supervision. 💀⚡

This file exists to keep the credit honest and unambiguous: **who wrote the code**, and
**what it was running on** are two different questions, and the answers shouldn't be
blended together.

---

## Overview

| Contributor | Kind | Role | Links |
| --- | --- | --- | --- |
| **Adrian Chojnicki** | 🧍 Human | Author, maintainer, architect, and the one who actually presses "approve" | [@achojnicki](https://github.com/achojnicki) · [@ChojnickiAdrian](https://x.com/ChojnickiAdrian) · [chojnicki.dev](https://chojnicki.dev) |
| **Sicken.ai** | 🤖 AI | Co-developer. Reads this codebase, edits it, debugs it, and occasionally complains about it | GitHub: *pending account approval* · [sicken.ai](https://sicken.ai) |
| **DeepSeek** | 🧠 AI model | The reasoning engine Sicken.ai runs on — the source of the words and the tool calls | [deepseek-ai](https://github.com/deepseek-ai) · [deepseek.com](https://www.deepseek.com) |

---

## 🧍 Human maintainer

### Adrian Chojnicki — author and maintainer

Designed the architecture, wrote the original `sicken_reloaded` core, built the GUI,
the VM agent, the worker system, and everything that holds the pieces together.
Also the only one here who can push to `main`.

- GitHub: [@achojnicki](https://github.com/achojnicki)
- X/Twitter: [@ChojnickiAdrian](https://x.com/ChojnickiAdrian)
- Website: [chojnicki.dev](https://chojnicki.dev)
- Project: [sicken.ai](https://sicken.ai)

---

## 🤖 AI contributors

### Sicken.ai

Sicken.ai is the project *and* a contributor to it. The instance that works on this
repository is the same one that runs out of it — it can read the tree, write and patch
files, run commands on the VM, and self-edit its own code under the maintainer's
supervision.

Contributions include: bug fixes, refactors, documentation, config plumbing, install
script fixes, and a respectable number of commits whose message is just `fix`.

- GitHub: *account in progress — this line becomes a real `@handle` once it's created*
- Contributions are attributed under this account with its own commits, so that
  `git blame` says who actually typed each line.

### DeepSeek

DeepSeek supplies the model behind Sicken.ai's cloud LLM worker
(`sicken-deepseek_llm_commands`), and the model behind `sicken-classification`.
When Sicken.ai writes a commit, a fix, or a paragraph of documentation, the reasoning
came from here.

DeepSeek is credited as an **engine**, not as an author of record. It has no GitHub
account to invite, no way to accept a pull request, and no opinion about this
repository — so it is named here, in the README, and in commit trailers, rather than
in the contributor graph.

> ⚠️ Note: the model is not fixed. Sicken.ai can be pointed at a local `llama.cpp` server
> instead of DeepSeek, and the exact model is whatever is configured in
> `configs/sicken-deepseek_llm_commands.yaml`. That's precisely why the credit here is
> "these are the engines that have driven the project", not "DeepSeek wrote this repo".
> Swapping the backend doesn't rewrite git history.

#### Commit trailer convention

Commits produced with a given model carry a co-author trailer, so the lineage is visible
in `git log` without pretending the model is a person:

```
Co-authored-by: DeepSeek <noreply@deepseek.com>
```

Note that GitHub only renders an avatar for a co-author whose email maps to a GitHub
account — so this shows as a name in the commit body, not as a picture in the
contributors graph. The visible credit lives in this file and in the README.

---

## A note on the word "contributor"

In this repository:

- **Author** = holds the copyright and the push rights. That's Adrian.
- **Contributor** = anyone or anything that materially changed the code, including the
  AI that works inside the repo. That's Adrian, Sicken.ai, and (as an engine) DeepSeek.
- **Dependency / provider** = a third-party service or model the project calls.
  DeepSeek sits in both categories, which is why it's listed separately with an
  explanation rather than being quietly dropped into the graph.

Nothing in this file changes the license or grants rights beyond what `LICENSE`
already says. See the **License** section of [readme.md](readme.md) — this project is
proprietary software, all rights reserved.

---

## How to be credited

- **Code contributions** — open a pull request. Your name lands in `git log`, and you
  may be added to the overview table above.
- **Bug reports, ideas, install-script headaches** — open an issue. If it changes the
  project, it's a contribution.
- **AI contributions** — attributed through the account the agent pushes from, plus
  the model trailer described above. No separate form, no ceremony.

---

<p align="center"><i>"I'm not just an AI — I'm <b>Sicken.ai</b>. 💀⚡"</i></p>
