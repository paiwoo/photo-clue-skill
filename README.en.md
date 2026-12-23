# Photo Clue

**Ask where a photo was taken. See the clues behind the answer. Turn them into an annotated image, a carousel or a short video when you want one.**

[中文](README.md) · [Downloads](https://github.com/paiwoo/photo-clue-skill/releases/latest) · [One annotated image](examples/arch/clue.png) · [39.9-second film](examples/arch/demo.mp4) · [Installation](docs/install.md) · [Contributing](CONTRIBUTING.md)

Open your project in Codex and send this message. The examples below use the main branch. A standalone release may be older. Check the VERSION file in the skill directory your agent actually loads.

> Install skills/photo-clue from https://github.com/paiwoo/photo-clue-skill in this project. Check that Codex can find it.

Start a fresh conversation in the same project. Select `$photo-clue`, attach a travel photo and ask “Where is this?” You can then ask for an annotated picture or a video of the comparisons.

<p align="center">
  <a href="examples/arch/clue.png"><img src="examples/arch/clue.png" width="336" alt="A still with two labeled clues in the landscape"></a>
  <a href="examples/arch/demo.mp4"><img src="examples/arch/preview.gif" width="252" alt="The same photo turned into a 39.9-second film, previewed at twice normal speed"></a>
</p>

<p align="center">One annotated image and a 2× preview of the film</p>

[Arch example sources and credits](examples/arch/CREDITS.md)

## Try the bridge tutorial

[Get the cropped photograph](examples/bridge/photo.png) · [Render the 36.7-second comparison](examples/bridge/README.md) · [Bridge sources and credits, including the answer](examples/bridge/CREDITS.md)

For a blind test, share only the crop in a clean project. For a reproducible local export, run the following command in the full repository with the rendering dependencies installed. The saved plan uses three independent views and contains the answer.

~~~sh
python skills/photo-clue/scripts/photo_clue.py video examples/bridge/plan.json --out bridge.mp4
~~~

## Start with one photo

Select `$photo-clue` in a vision-capable agent and attach an image. Ask “Where is this? What tells you that?” Expect a location at the precision supported by the evidence, visible clues and any unresolved questions. Ask for an offline reading to skip external lookups, including update checks.

A location question triggers research by default. The agent converts visible details into searches, compares real footage and photographs, and changes approach if the first view does not fit. If the available views still cannot separate two candidates, it should explain what it checked and which distinction remains unresolved. It reports a blocked lookup separately. A text answer needs no local rendering software.

The agent pauses after two consecutive rounds without a meaningful change, or after five minutes of active research without a supported candidate. It reports the narrowest defensible area, the evidence for and against each remaining candidate, weaker leads, and what might resolve the question. You can continue without hints, share a broad clue, or stop. When a clock is unavailable, only the round rule applies. The agent checks between lookups. No background timer runs.

What if two pictures each match half the scene? When the layout is what distinguishes two places, the agent looks for one independent photo or video frame that shows the features together. In [scenes 5 and 6](examples/bridge/README.md), follow the same daylight photograph from the small arch in the pier to the tower at the end of the long building. The export check verifies that the cited scenes use that same reference.

Say “Keep looking” to resume in the same conversation. The agent carries over the sources, competing explanations and open questions. A crop or repost is still the original photo. A failed request uses time but leaves the completed-round count unchanged. New hints stay separate from the first guess. [Replay the bridge record](docs/recipes.md#复核一份查证记录).

Ask “Show me the original next to the photos you found.” The [private review sheet](docs/recipes.md#把实拍并排看) keeps each view intact. Matching numbers point to details worth checking. A possible crop or mirror is flagged for source review. Low matches and counterexamples stay in the list. This feature is in the repository from 0.7.0. Check the version if using a release archive.

Continue in the same conversation when you want an output.

- “Mark those two clues on the photo.”
- “Make a four-page carousel. Keep the last page for the reveal.”
- “Put these two photos side by side and line up the outer windows.”
- “Make a vertical video of how you worked it out.”
- “Move the second label away from the window. Keep everything else.”

## Install

Copy the entire `skills/photo-clue` folder into the target project's `.agents/skills/`. The result should be `.agents/skills/photo-clue/SKILL.md`. Keep local edits before replacing any existing folder. Reload the client if necessary. You can also point your agent to [SKILL.md](skills/photo-clue/SKILL.md) directly. For a project-scoped CLI installation with Node.js 22.20.0 or later, run the following command.

~~~sh
npx skills add paiwoo/photo-clue-skill --skill photo-clue -a codex
~~~

The agent reads the photo and verifies sources when permitted. Local tools handle composition and export. Image rendering needs Python 3.9+, Pillow 9.2+ and a suitable font. Video adds FFmpeg with libx264, the AAC encoder for sound and ffprobe. Only the features you use require these dependencies.

## Run the example

For a side-by-side check with the bundled bridge photos, use a fresh output name. Python 3.9+ and Pillow 9.2+ are enough for thumbnail checks and the sheet. When OpenCV 4 with SIFT and NumPy are already available, the command also ranks details and screens for aligned crops. It never fetches images. Viewpoint changes can leave the bridge photos with no reliable markers. Inspect the structures yourself.

~~~sh
python skills/photo-clue/scripts/photo_clue.py rank examples/bridge/photo.png examples/bridge/near.jpg examples/bridge/wide.jpg examples/bridge/day.jpg --cross-check --sheet review.png
~~~

For long lists, use `rank input.jpg --list views/photos.txt --brief --report review.json --sheet review.png` (0.8.1+). The UTF-8 list contains one local path per line relative to its own folder. Check `source_first` for possible originals and `review_first` for other views or counterexamples. The report keeps all rows. With more than 16 references, the private sheet shows up to five from each group and keeps the original IDs. No recursive scans or uploads.

~~~sh
python tools/demo.py --out work/arch
~~~

Run from a checkout, with a new output directory. Add `--stills-only` to skip video or `--font PATH` for a Chinese-capable font. The example uses a known photograph and a prewritten plan. The seven scenes show how to test a proposed match. Source records and the comparisons supporting each claim are required for a finished investigation. The local scripts check structure. An agent must inspect the actual sources. Accuracy on unseen photos will vary. The agent can author plans in your language.

[![Seven views of Delicate Arch with a different landmark, a frame with the opposite orientation and two independent photographs.](examples/arch/pages.jpg)](examples/arch/demo.mp4)

The [review overlay](examples/arch/check.jpg) shows simulated mobile controls. Each page and animation frame is checked against visible areas including the top navigation, right-side actions and lower controls. Review on the target device before sharing. [Profiles and checks](docs/screens.md) · [Commands](docs/recipes.md) · [Test scope](docs/verification.md)

The optional local matcher keeps the raw inlier count. If at least half the inliers cluster in a pair of corners, a shared publisher logo can dominate. From 0.8.2 the review order discounts a cluster of four or more such points. Check what is visible in the scene, including real details near the edge. All original images and copy checks are preserved.

## Privacy and maintenance

Do not identify people, track their movements or locate private homes. The renderer does not transmit photos. A hosted vision model processes inputs according to its own terms. When permitted, an agent may check public GitHub release metadata up to once daily and ask before updating. Say “disable update reminders” to turn this off. A standalone archive supports offline comparison, explicit replacement and rollback. Use the original manager for managed installs.

Issues and pull requests are welcome. Use redacted examples. [MIT](LICENSE) covers the code and original documentation. Photographs and external tools retain their own terms.
