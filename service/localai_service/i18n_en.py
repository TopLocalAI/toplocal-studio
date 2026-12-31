"""English versions of the service's user-facing messages, keyed by the Chinese source."""

EN: dict[str, str] = {
    # jobs.py: job states
    "排队中": "Queued",
    "正在准备": "Preparing",
    "完成": "Done",
    "已取消": "Cancelled",
    "生成失败": "Failed",
    "本地引擎出错：{error}": "Local engine error: {error}",

    # uploads.py
    "找不到输入文件，请重新选择": "Input file not found. Please choose it again.",

    # server.py: API errors
    "不支持打开这个链接": "This link can't be opened.",
    "模型不存在": "Model not found",
    "有任务正在进行，请完成后再删除模型": "A job is running. Wait for it to finish before deleting models.",
    "未知的任务类型": "Unknown job type",
    "任务不存在": "Job not found",
    "作品不存在": "Item not found",
    "任务仍在进行，请先取消": "This job is still running. Cancel it first.",
    "文件不存在": "File not found",
    "没有收到文件": "No file received",
    "不支持这种文件格式": "Unsupported file format",
    "文件太大（上限 2 GB）": "File too large (2 GB max)",
    "图片文件已损坏或无法识别": "The image is damaged or not recognized.",

    # server.py: Kokoro voices (speech.KOKORO_VOICES)
    "晓晓 · 女声": "Xiaoxiao · Female",
    "晓伊 · 女声": "Xiaoyi · Female",
    "晓北 · 女声": "Xiaobei · Female",
    "晓妮 · 女声": "Xiaoni · Female",
    "云希 · 男声": "Yunxi · Male",
    "云健 · 男声": "Yunjian · Male",
    "云扬 · 男声": "Yunyang · Male",
    "云夏 · 男声": "Yunxia · Male",

    # downloads.py
    "这个模型需要先在 Hugging Face 上同意许可证，并在设置里填写访问令牌":
        "This model requires accepting its license on Hugging Face and adding an access token in Settings.",
    "无法获取模型文件列表（{status}）": "Couldn't get the model's file list ({status})",
    "下载服务器返回 {status}": "Download server returned {status}",
    "{name} 大小不对，请重试": "{name} has the wrong size. Please try again.",
    "{name} 校验失败，文件已删除，请重试": "{name} failed verification and was deleted. Please try again.",
    "磁盘空间不足：需要约 {size} GB": "Not enough disk space: about {size} GB needed",
    "下载失败：{error}": "Download failed: {error}",

    # catalog.py: model names, licenses, license notes
    "写作助手（歌词与提示词）": "Writing Assistant (lyrics and prompts)",
    "YuE2 3B（中文精唱）": "YuE2 3B (Chinese vocals)",
    "SenseVoice Small（极速识别）": "SenseVoice Small (fastest)",
    "Kokoro 82M（快速配音）": "Kokoro 82M (fast voiceover)",
    "LTX-2.5 Distilled（实验）": "LTX-2.5 Distilled (experimental)",
    "CC BY-NC 4.0（仅限非商用）": "CC BY-NC 4.0 (non-commercial only)",
    "YuE2 采用 CC BY-NC 4.0：仅限非商业用途，生成的歌曲请勿用于商业目的。":
        "YuE2 is licensed under CC BY-NC 4.0: non-commercial use only. Do not use generated songs commercially.",
    "FLUX.2 klein 9B 采用 FLUX 非商用许可证：仅限个人和非商业用途。":
        "FLUX.2 klein 9B uses the FLUX Non-Commercial License: personal and non-commercial use only.",
    "LTX-2.x 社区许可证：个人和非商用免费；年收入超过 1000 万美元的公司商用需另行授权；须遵守其使用政策。":
        "LTX-2.x Community License: free for personal and non-commercial use; companies with over $10M annual "
        "revenue need a separate commercial license; its acceptable use policy applies.",
    "LTX-2.x 社区许可证：个人和非商用免费；年收入超过 1000 万美元的公司商用需另行授权；须遵守其使用政策。"
    "文本编码器和解码器来自 Lightricks 官方仓库：请先登录 Hugging Face 同意许可证，并在设置里填写访问令牌。":
        "LTX-2.x Community License: free for personal and non-commercial use; companies with over $10M annual "
        "revenue need a separate commercial license; its acceptable use policy applies. The text encoder and "
        "decoders come from the official Lightricks repository: sign in to Hugging Face, accept the license, "
        "and add an access token in Settings.",

    # catalog.py: features
    "写歌 · 标准": "Song · Standard",
    "写歌 · 中文精唱": "Song · Chinese vocals",
    "一句话写词": "Lyrics from a sentence",
    "文字生成图片": "Text to image",
    "图片编辑": "Image editing",
    "文字 / 图片生成视频": "Text / image to video",
    "语音转文字": "Speech to text",
    "文字转语音 / 声音克隆": "Text to speech / voice cloning",

    # shared progress labels (image, video, sdcpp)
    "正在加载模型": "Loading model",
    "正在绘制": "Drawing",
    "正在重新绘制": "Drawing again",
    "可以把清晰度调到 480p 或缩短时长后再试，": "Try 480p or a shorter clip, ",
    "可以换成标准清晰度或更小的模型后再试，": "Try the standard resolution or a smaller model, ",
    "可以缩短歌曲时长后再试，": "Try a shorter song, ",
    "显卡显存不够用了：这次生成需要的显存超过了显卡当前能提供的。{advice}也可以关掉游戏、视频等占用显卡的程序。": "The graphics card ran out of memory: this needs more video memory than the card has free right now. {advice}or close games and video apps that use the graphics card.",
    "电脑内存不够用了。{advice}也可以关掉一些正在运行的程序后再试。": "The computer ran out of memory. {advice}or close some running apps and try again.",
    "磁盘空间不足，结果没法保存。请清理一些空间后再试。": "The disk is full, so the result could not be saved. Free up some space and try again.",
    "显卡驱动中途停止了响应。请重试一次；如果经常出现，建议更新显卡驱动或重启电脑。": "The graphics driver stopped responding. Try again; if it keeps happening, update the graphics driver or restart the computer.",
    "没有找到可用的显卡加速。请安装显卡厂商的最新驱动（NVIDIA、AMD 或 Intel）后再试。": "No graphics acceleration was found. Install the latest driver from NVIDIA, AMD or Intel and try again.",
    "这台电脑的处理器暂时不支持这个功能，我们正在适配。": "This computer's processor does not support this feature yet. We are working on it.",
    "这次生成没有成功，可能是电脑资源暂时紧张。请再试一次；如果仍然失败，点“复制错误详情”发给我们。": "This didn't work, possibly because the computer is short on resources right now. Try again; if it still fails, click \u201cCopy error details\u201d and send them to us.",
    "本地引擎长时间没有响应，已停止。请重试；如果仍然失败，请复制错误详情反馈给我们": "The local engine stopped responding and was stopped. Try again; if it keeps failing, copy the error details and send them to us.",
    "生成的图片是空白的，请换个提示词或改用标准清晰度再试": "The picture came out blank. Try another prompt or the standard resolution.",
    "正在解码": "Decoding",

    # engines/image.py
    "请先描述你想要的画面": "Describe the image you want first.",
    "图片模型未安装，请在设置里下载": "Image model not installed. Download it in Settings.",
    "生成完成，但没有找到图片": "Generation finished, but no image was found.",
    "请描述想怎么修改这张图": "Describe how you want to change this image.",
    "图片编辑模型未安装，请在设置里下载": "Image editing model not installed. Download it in Settings.",
    "编辑 · {text}": "Edit · {text}",
    "编辑完成，但没有找到图片": "Editing finished, but no image was found.",

    # engines/video.py
    "正在理解描述": "Reading the prompt",
    "正在加载视频模型": "Loading video model",
    "正在生成画面与声音": "Generating video and sound",
    "正在解码视频": "Decoding video",
    "正在合成视频与声音": "Muxing video and sound",
    "请描述想看到的画面和动作": "Describe the scene and motion you want to see.",
    "视频生成需要 24 GB 以上内存，这台电脑暂不支持": "Video generation needs 24 GB of memory or more. This computer isn't supported yet.",
    "视频模型未安装，请在设置里下载": "Video model not installed. Download it in Settings.",
    "正在补充镜头描述": "Expanding the shot description",
    "动起来 · {text}": "Animate · {text}",
    "生成完成，但没有找到视频": "Generation finished, but no video was found.",

    # engines/llm.py
    "写作助手模型未安装，请在设置里下载后再试，或切换到“我的歌词”模式":
        "Writing assistant model not installed. Download it in Settings, or switch to “My lyrics” mode.",
    "歌词生成失败，请换个描述再试一次": "Couldn't write lyrics. Try a different description.",

    # engines/music.py
    "本地新作": "New song",
    "请先输入歌曲描述或歌词": "Enter a song description or lyrics first.",
    "正在写歌词": "Writing lyrics",
    "纯音乐 · {text}": "Instrumental · {text}",
    "音乐模型未安装，请在设置里下载": "Music model not installed. Download it in Settings.",
    "正在规划旋律与结构": "Planning melody and structure",
    "正在生成演唱与编曲": "Generating vocals and arrangement",
    "正在完成混音": "Finishing the mix",
    "生成完成，但没有找到音频文件": "Generation finished, but no audio file was found.",
    "正在完成音频文件": "Finishing audio file",
    "请先生成一首可用的歌曲": "Generate a song first.",
    "歌曲": "Song",
    "{title} · 动效视频": "{title} · Visualizer video",

    # engines/media.py
    "正在渲染声音动效画面": "Rendering visualizer",

    # engines/speech.py
    "语音识别模型未安装，请在设置里下载": "Speech recognition model not installed. Download it in Settings.",
    "{name} · 文字稿": "{name} · Transcript",
    "正在读取音频": "Reading audio",
    "没有检测到有效的音频": "No usable audio found.",
    "正在切分语句": "Splitting into sentences",
    "没有检测到说话的声音": "No speech detected.",
    "正在识别文字": "Transcribing",
    "没有识别出文字": "No text was recognized.",
    "快速配音模型未安装，请在设置里下载": "Fast voiceover model not installed. Download it in Settings.",
    "请输入要朗读的文字": "Enter the text to read aloud.",
    "一次最多朗读 5000 字，请分段生成": "Up to 5,000 characters at a time. Split the text into parts.",
    "配音 · {text}": "Voiceover · {text}",
    "正在朗读": "Reading aloud",
    "配音模型未安装，请在设置里下载": "Voiceover model not installed. Download it in Settings.",
    "正在准备音色": "Preparing voice",
    "正在分析参考声音": "Analyzing reference voice",
    "参考录音太短，请提供 5 到 20 秒的清晰人声": "Reference recording is too short. Provide 5 to 20 seconds of clear speech.",
    "生成完成，但没有找到音频": "Generation finished, but no audio was found.",

    # Model picker (catalog.TASKS)
    "画质细腻，中英文字写得最准": "Fine detail; renders Chinese and English text most accurately",
    "速度最快，适合快速出草图，写字较弱": "Fastest, great for quick drafts; weaker at text",
    "质感和细节更好，适合人像和写实场景": "Richer texture and detail; good for portraits and realistic scenes",
    "改图最准，原图细节保留最好": "Most accurate edits; keeps the original details best",
    "速度快，16 GB 电脑也能用": "Fast; works on 16 GB computers",
    "文字或图片生成带声音的短视频，画面稳定": "Short videos with sound from text or an image; stable motion",
    "速度快、风格多，可以设定时长，中英文都能唱": "Fast, many styles, adjustable length; sings Chinese and English",
    "中文咬字最准，时长跟随歌词（仅限非商用）": "Clearest Chinese diction; length follows the lyrics (non-commercial only)",
    "准确又快，支持普通话、英语等多种语言": "Accurate and fast; Mandarin, English and many more languages",
    "方言和口音识别更稳，速度稍慢": "Better with dialects and accents; a bit slower",
    "速度极快，适合很长的录音": "Very fast; best for long recordings",
    "速度最快，中文预设音色；遇到英文自动换用 Qwen3-TTS": "Fastest, Chinese preset voices; switches to Qwen3-TTS for English words",
    "更自然，支持中英混读和声音克隆": "More natural; mixed Chinese and English, voice cloning",
    "约 40 秒": "about 40 s",
    "约 15 秒": "about 15 s",
    "Qwen-Image 2.1 Turbo": "Qwen-Image 2.1 Turbo",
    "画质最高，光影和细节最真实，书法字最好（较慢，仅限非商用）": "Highest quality: the most realistic light and detail, the best calligraphy (slower, non-commercial only)",
    "约 2 分钟": "about 2 min",
    "Qwen-Image 2.1 采用通义千问研究许可证：仅限研究和非商业用途。": "Qwen-Image 2.1 uses the Qwen Research License: research and non-commercial use only.",
    "约 20 秒": "about 20 s",
    "约 1 分钟": "about 1 min",
    "5 秒视频约 2 分钟": "about 2 min for 5 s of video",
    "1 分钟歌曲约 40 秒": "about 40 s for a 1-minute song",
    "1 小时录音约 3 分钟": "about 3 min per hour of audio",
    "1 小时录音约 5 分钟": "about 5 min per hour of audio",
    "1 小时录音约 1 分钟": "about 1 min per hour of audio",
    "几秒": "a few seconds",
    "十几秒": "10–20 s",
    # Prompt polishing
    "先写一句想法，再让写作助手润色": "Write an idea first, then let the writing assistant polish it.",
    "正在润色": "Polishing",
    "润色失败，请重试": "Polishing failed. Please try again.",

    # 0.2.0
    "有任务或下载正在进行，请完成后再更改模型位置":
        "A job or download is running. Wait for it to finish before changing the model location.",
    "HTDemucs（分轨）":
        "HTDemucs (stems)",
    "把歌曲分成人声、鼓、贝斯和其他乐器":
        "Splits a song into vocals, drums, bass and other instruments",
    "1 分钟歌曲约 20 秒":
        "about 20 s per minute of music",
    "速度快、风格多，可以设定时长，中文、英文、法文都能唱":
        "Fast, many styles, adjustable length; sings in Chinese, English and French",
    "更自然，支持法语、中英混读和声音克隆":
        "More natural; French, mixed Chinese and English, and voice cloning",
    "分轨模型未安装，请在设置里下载":
        "Stem separation model not installed. Download it in Settings.",
    "分轨 · {name}":
        "Stems · {name}",
    "正在加载分轨模型":
        "Loading stem separation model",
    "正在分离人声与乐器":
        "Separating vocals and instruments",
    "正在输出各条音轨":
        "Writing separated stems",
    "正在合成伴奏":
        "Mixing accompaniment",
    "分轨完成，但没有找到音轨文件":
        "Stem separation finished, but no stem files were found.",
    "低沉男声 · 法语":
        "Deep male · French",
    "年轻男声 · 法语":
        "Young male · French",
    "柔和女声 · 法语":
        "Soft female · French",
    "专业女声 · 法语":
        "Professional female · French",
    "纪录片旁白 · 法语":
        "Documentary narrator · French",
    "电视主持 · 法语":
        "TV presenter · French",
    "中文音色暂不支持朗读法语，请改选法语音色或使用自己的录音":
        "Chinese voices cannot read French well. Choose a French voice or use your own recording.",
    "极速模型暂不支持该语言，请在设置里下载标准或高精度语音识别模型":
        "The fast model doesn't support this language yet. Download the Standard or Accurate speech model in Settings.",
    "法语参考音频文件缺失":
        "French reference audio file is missing.",
    "模型目录不可用，请检查磁盘或网络盘是否已连接":
        "Model folder is unavailable. Check that the disk or network drive is connected.",
    "没有找到可下载的模型文件":
        "No downloadable model files were found.",
    "模型目录路径无效":
        "Invalid model folder path.",
    "模型目录必须是绝对路径":
        "Model folder must be an absolute path.",
    "所选目录不存在":
        "The selected folder does not exist.",
    "所选路径不是文件夹":
        "The selected path is not a folder.",
    "所选目录没有写入权限":
        "No write permission for the selected folder.",

    # 0.2.0
    "换场景、换衣服时人物最像本人，适合保持角色一致":
        "Keeps a person most recognizable across new scenes and outfits; best for consistent characters",
    "独立显卡约 1 分钟": "about 1 min on a graphics card",
    "Mac 上较慢：M2 约 20 分钟，芯片越强越快":
        "slower on Mac: about 20 min on an M2, less on faster chips",

    # 0.2.0
    "Qwen3-ForcedAligner（字幕精确对齐）":
        "Qwen3-ForcedAligner (precise subtitles)",

    # 0.2.0
    "{name} · 重做":
        "{name} · Repaint",
    "请指定有效的重做起止时间":
        "Please specify a valid start and end time.",
    "开始时间不能小于 0 秒":
        "Start time cannot be less than 0 seconds.",
    "结束时间必须大于开始时间":
        "End time must be after start time.",
    "选段时长不能少于 3 秒":
        "Selected section must be at least 3 seconds long.",
    "选段时长不能超过 60 秒":
        "Selected section cannot exceed 60 seconds.",
    "结束时间不能超过歌曲总时长":
        "End time cannot exceed the song's duration.",
    "音频时长不足 3 秒，无法选段重做":
        "Audio is shorter than 3 seconds and cannot be repainted.",
    "正在分析原曲选段":
        "Analyzing original section",
    "正在重做选段":
        "Repainting selected section",
    "正在衔接原曲":
        "Blending with original audio",
    "正在精确对齐字幕":
        "Aligning subtitles",
    "找不到原始转写作品":
        "Original transcript not found.",
    "请输入修改后的文字":
        "Enter the edited text.",
    "文字稿":
        "Transcript",
    "正在重新对齐字幕":
        "Updating subtitle timings",
    "找不到原始字幕时间信息":
        "Original subtitle timings not found.",
    "音频":
        "Audio",
    "去配乐模型未安装，请在设置里下载":
        "Voice isolation model not installed. Download it in Settings.",
    "去配乐 · {name}":
        "Voice only · {name}",
    "正在加载人声分离模型":
        "Loading voice isolation model",
    "正在分离人声与背景音":
        "Separating voice from background",
    "正在输出音频":
        "Writing audio files",
    "去配乐完成，但没有找到音轨文件":
        "Voice isolation finished, but no audio tracks were found.",
    "正在合成背景音":
        "Mixing background track",
    "正在合成视频":
        "Building video with isolated voice",

    # 0.2.0
    "没有检测到说话的声音。如果是歌曲，或背景音乐很大，请先用“去配乐”提取人声，再转写":
        "No speech detected. For songs or loud background music, use “Voice only” first, then transcribe the result.",

    # 0.2.0
    "FunASR 模型许可证：可以自由使用，使用和分享时须注明来源与作者，并保留模型名称。":
        "FunASR Model License: free to use; credit the source and authors and keep the model name when using or sharing it.",

    # 0.2.0
    "FLUX Kommunity 许可证：年收入低于 500 万美元的个人和公司可以商用生成的作品；公开发布前请自行审核内容，并按当地法律标注 AI 生成。This FLUX Model is licensed by Black Forest Labs Inc. under the FLUX Kommunity License. Copyright Black Forest Labs Inc.":
        "FLUX Kommunity License: people and companies with yearly revenue under US$5 million may use the results commercially. Review results before publishing and label them as AI-generated where the law requires it. This FLUX Model is licensed by Black Forest Labs Inc. under the FLUX Kommunity License. Copyright Black Forest Labs Inc.",
    "Magenta RealTime 3 采用 CC BY 4.0：可以商用，发布作品时请注明使用了 Google Magenta RealTime 3。":
        "Magenta RealTime 3 is CC BY 4.0: commercial use is allowed; credit Google Magenta RealTime 3 when you publish.",
    "人物最像本人，速度也快，换场景、换衣服首选":
        "Keeps a person most recognizable, and fast; first choice for new scenes and outfits",
    "独立显卡约 15 秒":
        "about 15 s on a graphics card",
    "人物相似度高，没有收入限制，可以放心商用":
        "Strong likeness; commercial use with no revenue limit",
    "M2 约 5 分钟，芯片越强越快":
        "about 5 min on an M2, less on faster chips",
    "给人声或乐器录音配上鼓、贝斯和其他乐器":
        "Adds drums, bass and other instruments to a vocal or instrument recording",
    "1 分钟录音约半分钟":
        "about 30 s per minute of audio",
    "七种语言配音，用一句话描述就能设计音色":
        "Voiceover in seven languages; design a voice by describing it",
    "显存 10 GB 左右的显卡也能生成，速度快，画面稳定，成片无声":
        "Works on graphics cards with about 10 GB; fast and stable, silent clips",
    "5 秒视频约 40 秒":
        "about 40 s for a 5 s clip",

    # 0.2.0
    "正在生成画面":
        "Generating video",
    "正在导出视频":
        "Exporting video",
    "{name} · 配伴奏":
        "{name} · Accompaniment",
    "配伴奏模型未安装，请在设置里下载":
        "Accompaniment model not installed. Download it in Settings.",
    "请至少选择一种伴奏乐器":
        "Select at least one accompaniment instrument.",
    "录音时长不足 3 秒，无法配伴奏":
        "Recording is shorter than 3 seconds and cannot be accompanied.",
    "录音时长超过 5 分钟，请截取后再试":
        "Recording is longer than 5 minutes. Trim it and try again.",
    "正在加载配伴奏模型":
        "Loading accompaniment model",
    "正在生成伴奏":
        "Generating accompaniment",
    "正在混合原声与伴奏":
        "Mixing original audio and accompaniment",
    "请输入音色描述":
        "Describe the voice you want first.",
    "音色描述最多 200 字":
        "Voice description can be at most 200 characters.",
    "Ming 3.0 配音模型未安装，请在设置里下载":
        "Ming 3.0 voiceover model is not installed. Download it in Settings.",
    "Ming 3.0 暂不支持该语言，请改用 Qwen3-TTS":
        "Ming 3.0 does not support this language yet. Switch to Qwen3-TTS instead.",
    "正在拼接音频":
        "Joining audio segments",

    # 0.2.0
    "法语音色朗读中文需要 Ming 3.0，请在设置里下载，或改选中文音色":
        "Reading Chinese with a French voice needs Ming 3.0. Download it in Settings, or choose a Chinese voice.",
    "1 分钟录音：M2 约 3 分钟，芯片越强越快":
        "per minute of audio: about 3 min on an M2, less on faster chips",
}
