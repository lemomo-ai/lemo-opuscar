# Flat Space Explainer — মোবাইলে AI ব্যবহার করে সময় বাঁচানোর ৫টি স্মার্ট টিপস

এই ফোল্ডারটি `lemo-opuscar`-এর **`flat-space-explainer`** স্টাইলে একটি রেডি-টু-রেন্ডার **9:16 (1080×1920, 30 fps)** বাংলা ভিডিও সেটআপ।

## ফাইলসমূহ
- `script.json` — ৭টি সিন (Hook + ৫টি টিপস + CTA), বাংলা ভয়েসওভার ও কালার কনফিগ।
- `index.html` — ডিপ স্পেস গ্রিড, টুইঙ্কলিং স্টার, অরবিটাল রিং, `1–5` স্টেপ ট্র্যাকার, ভেক্টর SVG আইকন ও সিঙ্কড বাংলা ক্যাপশন।
- `render.py` — `edge-tts` বাংলা ভয়েসওভার (`bn-BD-PradeepNeural`), পিওর পাইথন BGM ও UI SFX (`whoosh`, `pop`, `chime`), আরবি-মুক্ত বাংলা `.srt` সাবটাইটেল, Playwright ফ্রেম ক্যাপচার ও FFmpeg মিক্সিং।
- `render.sh` — এক কমান্ডে ডিপেন্ডেন্সি ইনস্টল ও রেন্ডার করার স্ক্রিপ্ট।

## লোকালে বা Termux/PC-তে রান করার নিয়ম
```bash
bash projects/ai-mobile-5-tips/render.sh
```
আউটপুট তৈরি হবে:
- `projects/ai-mobile-5-tips/out/ai_mobile_5_tips.mp4`
- `projects/ai-mobile-5-tips/out/ai_mobile_5_tips.srt`

## GitHub Actions দিয়ে রেন্ডার করার নিয়ম (মোবাইল থেকে)
GitHub API টোকেনে `workflow` পারমিশন না থাকায় `.github/workflows/render-ai-tips.yml` ফাইলটি আপনার নিজের হাতে যোগ করতে হবে:

1. আপনার রিপো `ranayeasin39-debug/lemo-opuscar`-এ `.github/workflows/render-ai-tips.yml` নামে নতুন ফাইল বানান।
2. নিচের কোডটি পেস্ট করে Commit করুন:

```yaml
name: Render AI 5 Tips (flat-space-explainer)

on:
  workflow_dispatch:

jobs:
  render:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4

      - uses: actions/setup-python@v5
        with:
          python-version: "3.11"

      - name: Install system deps (FFmpeg + Bengali font)
        run: |
          sudo apt-get update
          sudo apt-get install -y ffmpeg fonts-noto-core

      - name: Render video
        run: bash projects/ai-mobile-5-tips/render.sh

      - name: Upload MP4 & SRT
        uses: actions/upload-artifact@v4
        with:
          name: ai-mobile-5-tips-video
          path: |
            projects/ai-mobile-5-tips/out/ai_mobile_5_tips.mp4
            projects/ai-mobile-5-tips/out/ai_mobile_5_tips.srt
```

3. এরপর রিপোর **Actions** ট্যাবে গিয়ে **Render AI 5 Tips (flat-space-explainer)** -> **Run workflow** চাপুন। কাজ শেষে `ai-mobile-5-tips-video` আর্টিফ্যাক্ট থেকে সরাসরি MP4 ডাউনলোড করতে পারবেন।
