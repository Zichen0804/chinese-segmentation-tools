# Chinese Segmentation Tools

**Chinese Review 1.4** combines voting across four to seven tokenizers and manual word segmentation for developing a human-reviewed Chinese reference corpus. Open a corpus directly, compare the original boundaries and the vote, and use the character-gap editor to record the final tokens.

| Platform | Version 1.4.2 download |
| --- | --- |
| Windows x64 | [Chinese Review for Windows](https://github.com/Zichen0804/chinese-segmentation-tools/releases/download/v1.4.2/Chinese_Review_1.4.2_Windows_x64.zip) |
| macOS 12+ on Apple Silicon | [Chinese Review for Apple Silicon](https://github.com/Zichen0804/chinese-segmentation-tools/releases/download/v1.4.2/Chinese_Review_1.4.2_macOS_arm64.zip) |

Extract the ZIP and open Chinese Review. On Mac, move the app to Applications. Its native opening window loads the review runtime after you select a corpus or open Reference. Open a `.tok`, `.conllu`, `.txt`, `.doc`, or `.docx` file. Supplied tokens become Original. For raw text, COMBO-SEG supplies Original and casts one vote. Select **Keep original**, **Keep vote**, or **Enter my own**. B saves Original and advances, N saves Vote and advances, and M opens the manual editor. The guide contains 84 entries with the original CTB examples above a Chinese summary and the three HK changes in their relevant sections. Simplified Chinese search terms are converted offline to Hong Kong traditional Chinese. The UPOS tab lists all 17 UD v2 part-of-speech tags on one offline page. Both platforms start with Open corpus, Reference, and a labeled UI language selector. Choose **Skip sentence** to keep Original and move on. **Export .tok…** works at any point. For pending sentences, choose Original or Vote at export. They stay pending when you reopen the corpus. See the [usage notes](reference-corpus/Read%20me.txt) and [version 1.4.2 release](https://github.com/Zichen0804/chinese-segmentation-tools/releases/tag/v1.4.2). Use Reference to search UD Chinese-HK r2.19 offline in either Chinese script. Switch between English, simplified or traditional Chinese, Polish, and Portuguese. After voting you can save an XLSX with a sheet per participating voter and a row per sentence. Both downloads include Python. The Apple Silicon app installs all Python packages locally without PyPI. First use may still download model weights. Windows also downloads packages.

The original five voters are COMBO-SEG, Jieba, HanLP, THULAC and Baidu LAC. PKUSEG (the original mixed-domain model) is selected by default. Add Stanford CoreNLP by selecting a local installation with Chinese models. Each contributes one vote. An alternative needs a strict majority of the selected panel within its disagreement span.

## Earlier applications (0.x)

Two desktop applications for comparing Chinese word boundaries and recording human revisions. Chinese Voting produces a tokenized corpus and an Excel audit. Chinese Review opens that audit and lets a reviewer accept or correct each sentence.

## Download

Open the [0.1.1 release](https://github.com/Zichen0804/chinese-segmentation-tools/releases/tag/v0.1.1) for the standalone apps, or [0.1.2](https://github.com/Zichen0804/chinese-segmentation-tools/releases/tag/v0.1.2) for the updated Mac voting app. Expand **Assets**. Download one ZIP for each app.

| Computer | Chinese Voting | Chinese Review |
| --- | --- | --- |
| Windows x64 | `Chinese_Voting_Windows_x64.zip` | `Chinese_Review_Windows_x64.zip` |
| Mac with Apple silicon | `Chinese_Voting_Mac_Apple_Silicon.zip` | `Chinese_Review_Mac.zip` |
| Mac with an Intel processor | `Chinese_Voting_Mac_Intel.zip` | `Chinese_Review_Mac.zip` |

Extract each ZIP. Open the executable on Windows or move the application to Applications on macOS and open it. The distributions include Python. Chinese Voting downloads tokenizer packages and models on its first run and needs several GB of disk space. Chinese Review works offline. The Mac builds target macOS 12 or later. These distributions are unsigned.

## Chinese Voting

1. Select a tokenized `.tok`, annotated `.conllu`, or unsegmented Chinese Word document (`.docx`).
2. Choose a results folder and click **Run voting**.
3. Open the Excel report to inspect the word boundaries from COMBO-SEG, Jieba, HanLP, THULAC and Baidu LAC. **Changes** lists the edits applied to the baseline. **All tokens** shows one token per cell. The voted corpus is saved as a new `.tok` file.

For pretokenized input, the original segmentation is the baseline. For Word input, COMBO-SEG supplies the baseline and casts one of the five votes. Within a span delimited by boundaries shared by all systems and the baseline, at least three tokenizers must propose the same alternative segmentation for the app to apply it. The app preserves a sentence if a tokenizer changes its character sequence and protects existing discourse-unit starts when available. CoNLL-U input yields token-only output. Majority agreement is a proposal for human review.

On macOS, Chinese Voting downloads each HanLP archive in one request. If a download fails, use **Open download** to get the ZIP in your browser, or **Choose ZIP** to select a copy from another computer. Keep the ZIP compressed. The app verifies the selected file and resumes voting.

## Chinese Review

1. Open the `*_audit.xlsx` workbook produced by Chinese Voting.
2. Compare the original and the vote side by side. Yellow marks words with different boundaries.
3. Choose **Keep original**, **Keep vote**, or **Enter my own**. The app disables **Keep vote** when both versions have the same boundaries. To make a manual correction, separate words with spaces and preserve the original characters and punctuation.
4. Click **Save decision & continue**. Reopening the same workbook under the same user account resumes saved decisions.
5. After reviewing every sentence, click **Export revised files** for a revised Excel audit and token-only `.tok` file. The report retains the automatic votes and records each review decision.

## License

The original application and build code for Chinese Voting and Chinese Review is licensed under the GNU General Public License, version 3 or (at your option) any later version (`GPL-3.0-or-later`). Third-party software, models, and corpus-derived data retain their respective licenses. See [LICENSE](LICENSE) and [NOTICE.txt](NOTICE.txt).

## Source and acknowledgments

The voting application is in `portable/src/`. The reviewer is in `reviewer/app/`. The corresponding `build/` directories contain the desktop packaging code. See [BUILD.md](BUILD.md) for the build inputs.

Chinese Voting uses COMBO-SEG 0.1.6 and the CLARIN-PL Chinese GSD UD 2.17 segmentation checkpoint. It also uses Jieba, HanLP, THULAC and Baidu LAC. Their maintainers provide the underlying tokenizers and models. The sentence index supports the Chinese DISRPT 2025 corpora. The releases include CPython from Astral's python-build-standalone project. Chinese Review uses openpyxl and et_xmlfile. Third-party components retain their own licenses. The COMBO-SEG wheel declares GPL-3.0-or-later; its source is included in the wheel and the GPL text is in [licenses/](licenses/).

[COMBO-SEG](https://pypi.org/project/combo-seg/) · [Chinese checkpoint](https://huggingface.co/clarin-pl/combo-seg-bert-base-chinese-chinese-gsd-ud2.17) · [DISRPT 2025](https://github.com/disrpt/sharedtask2025) · [Portable Python](https://github.com/astral-sh/python-build-standalone)
