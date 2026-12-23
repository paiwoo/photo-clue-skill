# Photo Clue

**Send a photo and ask “Where is this?”** This open-source skill helps a vision agent find other views of the same place, point out what matches and explain why a similar location might be wrong.

[中文](README.md) · [Download the skill](https://github.com/paiwoo/photo-clue-skill/releases/latest) · [Install and update](docs/install.md) · [Changelog](CHANGELOG.md)

<p align="center">
  <a href="examples/arch/clue.png"><img src="examples/arch/clue.png" width="40%" alt="An annotated photo showing the right foot of an arch and the curved slope beneath it"></a>
  <a href="examples/arch/demo.mp4"><img src="examples/arch/preview.gif" width="30%" alt="Preview at twice normal speed comparing the input with another arch, a video frame and two independent photographs"></a>
</p>

**One photo, three formats** · [Annotated image](examples/arch/clue.png) · [Seven-page carousel](examples/arch/pages.jpg) · [39.9-second video](examples/arch/demo.mp4) · [Sources and credits](examples/arch/CREDITS.md)

## Try it with one photo

Send this to an agent that supports skills.

> Install skills/photo-clue from https://github.com/paiwoo/photo-clue-skill in the current project. Check that you can load it.

Open a fresh conversation in the same project. Select Photo Clue (type `$photo-clue` in Codex) and attach a travel photo or [this unlabeled crop](examples/bridge/photo.png). Asking for the location gives you an answer, the evidence and links to the sources. You can stop there or ask for an output in the same conversation.

| What you want | What to ask for |
| --- | --- |
| A comparison | Show me the two photos side by side and mark the corresponding details. |
| An annotated image | Circle the two strongest clues and explain what to look for. |
| A carousel | Make a 3:4 carousel. Save the answer for the last page. |
| A video | Make a 9:16 video showing how you ruled out the other places. |

## Which bridge is it?

Look for a small arch in the pier and a low square tower at the far end of a long building. Two separate close-ups can show you each detail. **A single wide shot lets you check where they sit relative to each other.**

The [bridge walkthrough](examples/bridge/README.md) compares two other bridges first. One lacks a visible opening in the pier. The other has a row of pointed roofs. In scenes 5 and 6, follow the same daylight photograph from the pier to the tower. To try the puzzle yourself, share only the crop in a fresh project before opening the [answer and credits](examples/bridge/CREDITS.md).

- **Lots of similar photos?** The agent separates likely crops and reposts from other views. It can also [review a local collection](docs/recipes.md#本地参考很多时) and show you which photos to inspect first.
- **Still uncertain?** After two rounds without progress or five minutes of research without a supported candidate, the agent [pauses](docs/recipes.md#查到哪一步停下来). It reports the area it can defend, alternatives and the missing evidence. Say “Keep looking” to resume.
- **Making a carousel or video?** Show the comparisons before the reveal. Each key claim links back to [the evidence](skills/photo-clue/references/evidence.md). Export checks every page and frame against [simulated mobile layouts](docs/screens.md).

## Run locally

For a text answer, use a vision agent with public web search. Ask for an offline reading to skip lookups and separate observations from guesses. You can also point your agent directly to [SKILL.md](skills/photo-clue/SKILL.md).

<details>
<summary>Install from the terminal or a standalone archive</summary>

Run this in the target project with [Vercel Skills](https://github.com/vercel-labs/skills) and Node.js 22.20.0+.

~~~sh
npx skills add paiwoo/photo-clue-skill --skill photo-clue -a codex
~~~

For a manual install, download the standalone `photo-clue-VERSION.zip` from [Releases](https://github.com/paiwoo/photo-clue-skill/releases/latest). Extract the entire `photo-clue` folder into the project's `.agents/skills/` directory. Check for `.agents/skills/photo-clue/SKILL.md`. Follow the [update instructions](docs/install.md) for your original install method.

</details>

<details>
<summary>Render the 36.7-second bridge video or the arch carousel</summary>

Run these from the full repository with fresh output paths. Both projects include source material and saved research for offline playback. The standalone skill omits the examples.

~~~sh
python skills/photo-clue/scripts/photo_clue.py video examples/bridge/plan.json --out bridge.mp4
python tools/demo.py --stills-only --out work/arch
~~~

- Images require Python 3.9+, Pillow 9.2+ and a font covering your text. The examples use Chinese. Video adds FFmpeg, ffprobe and libx264, plus AAC for sound.
- [Side-by-side reviews](docs/recipes.md#把实拍并排看) work with Python and Pillow. OpenCV 4 with SIFT and NumPy optionally adds local feature matching, crop checks and warnings about shared corner graphics.
- The arch example uses a known location. Watch how the [seven-scene plan](examples/arch/plan.json) handles a video frame where the narrow foot appears on the opposite side.

</details>

## Privacy and feedback

Use your own travel photos or public landmarks. Never track people or locate private homes. Local scripts do not upload photos to image search services. Hosted models process inputs under their own policies. When permitted, the agent can check for stable releases and ask before updating.

[Open an issue](https://github.com/paiwoo/photo-clue-skill/issues) or [send a pull request](CONTRIBUTING.md) for incorrect matches, layout problems or feature ideas. Remove private information first.

[Commands](docs/recipes.md) · [Verification](docs/verification.md) · [Project structure](docs/maintainers.md) · [Security](SECURITY.md) · [MIT license](LICENSE)
