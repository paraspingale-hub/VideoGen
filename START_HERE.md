# Open your reel studio

Double-click **Backbench Bytes** on your Desktop, or open [the local dashboard](http://127.0.0.1:8766).

1. In **Create reels**, enter a topic. Use **Add instructions or sources** for optional notes and official documentation links.
2. Click **Create 4 reels**. When today’s allowance is full, the button says **Queue 4 reels** and saves the topic for later.
3. Watch the batch’s actual production stage below the form. No script approval is required.
4. Open **My reels** to play videos, download them, copy captions/scripts or open the Drive folder.

Keep this Mac awake, online and logged in. Closing the browser does not stop a running batch. The limit is four finished reels per Indian calendar day. **System status** shows connections, enabled keys and the worker; **Check queue now** wakes the existing worker without bypassing its limit. **Reconnect Google** opens the existing Google setup flow when authorization needs renewal.

Failed batches have a Retry button. A batch needing sources offers **Fix sources & retry**. Verified local videos remain downloadable if Google upload needs reconnection; the Drive link appears after successful delivery.

The dashboard has its own local background service. Installation and recovery commands, if ever needed:

```sh
cd '/Users/paraspingale/Desktop/Projects/videogeneration '
uv run --extra voice reel-factory dashboard install
uv run --extra voice reel-factory dashboard open
```

## Optional: enter topics through Google Sheets

1. Open the [Topics tab](https://docs.google.com/spreadsheets/d/10uDAVRKzjEeKYddmIU-EPf0PVfLUdTxYeAKSpXqfwY0/edit#gid=603136125).
2. Use a **new empty row**. Enter the topic in **B**. Add optional instructions in **C**, and official documentation URLs in **D** for subjects outside the source registry. Separate URLs with commas or newlines.
3. Leave **A and E–G blank**. The worker assigns an ID and reports progress there.
4. Keep this Mac awake and logged in. It checks every five minutes, creates up to four reels per Indian calendar day, and puts finished links in the [Reels tab](https://docs.google.com/spreadsheets/d/10uDAVRKzjEeKYddmIU-EPf0PVfLUdTxYeAKSpXqfwY0/edit#gid=2033188043) and [Backbench Bytes Drive folder](https://drive.google.com/drive/folders/1vEt0_eWXDh05ThkQkL9_a8_CxlrQDn7q).

Example: B = `Binary search`; C = `Explain with a sorted list, define every term, include a simple interview takeaway.` The current registry includes EDA, Redis, arrays, binary search and load balancing. Other topics need official source URLs in D.

New reels use English, natural male Kokoro narration, dark animations, **45–55 second stories at 1×**, and the CTA **Save for interviews.** Each explanation follows a relatable student or everyday example, with a question, consequence and payoff. Future topics use this approach automatically. Existing faster reels stay available alongside their revisions. Finished packages include the video, thumbnail, script, social caption, sources, subtitles and verification report. The worker requires no routine approval and does not post to Instagram.

The revised EDA batch is labelled **Revised stories**. **Saved locally** means the videos are ready to watch and download in My reels. If the day's four Drive deliveries are already used, they wait for the next Indian calendar day's allowance; no new input or approval is required.

Use a new row for each new batch; changing a completed row does not request another batch. Extra topics wait after the daily limit is reached. `Failed`, `PartialFailed` and `NeedsSources` need attention to the error in G; after correcting the problem, set E to `Retry`. Successful reels in a partial batch are reused. Saved content candidates and feedback survive retries.

The background runtime and its logs are in `~/Library/Application Support/Backbench Bytes/app`. Project source is in `/Users/paraspingale/Desktop/Projects/videogeneration ` (the final space is part of the folder name). After editing source or credentials, redeploy with:

```sh
cd '/Users/paraspingale/Desktop/Projects/videogeneration '
uv run --extra voice reel-factory schedule --install
```

Only Gemini key slot 3 is enabled for generation. The other three authenticate but remain disabled until their owning projects are confirmed on the Free tier without linked billing. No paid upgrade, billing account, trial or payment method is created by this workflow.
