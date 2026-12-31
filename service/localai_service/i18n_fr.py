"""French versions of the service's user-facing messages, keyed by the Chinese source."""

FR: dict[str, str] = {
    # jobs.py: job states
    "排队中": "En file d'attente",
    "正在准备": "Préparation",
    "完成": "Terminé",
    "已取消": "Annulé",
    "生成失败": "Échec",
    "本地引擎出错：{error}": "Erreur du moteur local : {error}",

    # uploads.py
    "找不到输入文件，请重新选择": "Fichier d'entrée introuvable. Veuillez le sélectionner à nouveau.",

    # server.py: API errors
    "不支持打开这个链接": "Impossible d'ouvrir ce lien.",
    "模型不存在": "Modèle introuvable",
    "有任务正在进行，请完成后再删除模型": "Une tâche est en cours. Attendez qu'elle se termine avant de supprimer des modèles.",
    "未知的任务类型": "Type de tâche inconnu",
    "任务不存在": "Tâche introuvable",
    "作品不存在": "Création introuvable",
    "任务仍在进行，请先取消": "Cette tâche est encore en cours. Annulez-la d'abord.",
    "文件不存在": "Fichier introuvable",
    "没有收到文件": "Aucun fichier reçu",
    "不支持这种文件格式": "Format de fichier non pris en charge",
    "文件太大（上限 2 GB）": "Fichier trop volumineux (2 Go max)",
    "图片文件已损坏或无法识别": "L'image est endommagée ou non reconnue.",

    # server.py: Kokoro voices (speech.KOKORO_VOICES)
    "晓晓 · 女声": "Xiaoxiao · Femme",
    "晓伊 · 女声": "Xiaoyi · Femme",
    "晓北 · 女声": "Xiaobei · Femme",
    "晓妮 · 女声": "Xiaoni · Femme",
    "云希 · 男声": "Yunxi · Homme",
    "云健 · 男声": "Yunjian · Homme",
    "云扬 · 男声": "Yunyang · Homme",
    "云夏 · 男声": "Yunxia · Homme",

    # downloads.py
    "这个模型需要先在 Hugging Face 上同意许可证，并在设置里填写访问令牌":
        "Ce modèle nécessite d'accepter sa licence sur Hugging Face et d'ajouter un jeton d'accès dans les Réglages.",
    "无法获取模型文件列表（{status}）": "Impossible de récupérer la liste des fichiers du modèle ({status})",
    "下载服务器返回 {status}": "Le serveur de téléchargement a renvoyé {status}",
    "{name} 大小不对，请重试": "La taille de {name} est incorrecte. Veuillez réessayer.",
    "{name} 校验失败，文件已删除，请重试": "La vérification de {name} a échoué et le fichier a été supprimé. Veuillez réessayer.",
    "磁盘空间不足：需要约 {size} GB": "Espace disque insuffisant : environ {size} Go nécessaires",
    "下载失败：{error}": "Échec du téléchargement : {error}",
    "模型目录不可用，请检查磁盘或网络盘是否已连接":
        "Le dossier des modèles est indisponible. Vérifiez que le disque ou le lecteur réseau est connecté.",
    "没有找到可下载的模型文件": "Aucun fichier de modèle téléchargeable n'a été trouvé.",

    # settings.py
    "模型目录路径无效": "Chemin du dossier des modèles invalide.",
    "模型目录必须是绝对路径": "Le dossier des modèles doit être un chemin absolu.",
    "所选目录不存在": "Le dossier sélectionné n'existe pas.",
    "所选路径不是文件夹": "Le chemin sélectionné n'est pas un dossier.",
    "所选目录没有写入权限": "Aucune autorisation d'écriture sur le dossier sélectionné.",

    # catalog.py: model names, licenses, license notes
    "写作助手（歌词与提示词）": "Assistant d'écriture (paroles et prompts)",
    "YuE2 3B（中文精唱）": "YuE2 3B (chant chinois)",
    "SenseVoice Small（极速识别）": "SenseVoice Small (ultra-rapide)",
    "Kokoro 82M（快速配音）": "Kokoro 82M (voix off rapide)",
    "LTX-2.5 Distilled（实验）": "LTX-2.5 Distilled (expérimental)",
    "CC BY-NC 4.0（仅限非商用）": "CC BY-NC 4.0 (usage non commercial uniquement)",
    "YuE2 采用 CC BY-NC 4.0：仅限非商业用途，生成的歌曲请勿用于商业目的。":
        "YuE2 est sous licence CC BY-NC 4.0 : usage non commercial uniquement. N'utilisez pas les chansons générées à des fins commerciales.",
    "FLUX.2 klein 9B 采用 FLUX 非商用许可证：仅限个人和非商业用途。":
        "FLUX.2 klein 9B utilise la licence non commerciale FLUX : usage personnel et non commercial uniquement.",
    "LTX-2.x 社区许可证：个人和非商用免费；年收入超过 1000 万美元的公司商用需另行授权；须遵守其使用政策。":
        "Licence communautaire LTX-2.x : gratuite pour un usage personnel et non commercial ; une licence commerciale "
        "distincte est requise pour les entreprises dépassant 10 M$ de chiffre d'affaires annuel ; soumise à sa politique d'utilisation.",
    "LTX-2.x 社区许可证：个人和非商用免费；年收入超过 1000 万美元的公司商用需另行授权；须遵守其使用政策。"
    "文本编码器和解码器来自 Lightricks 官方仓库：请先登录 Hugging Face 同意许可证，并在设置里填写访问令牌。":
        "Licence communautaire LTX-2.x : gratuite pour un usage personnel et non commercial ; une licence commerciale "
        "distincte est requise pour les entreprises dépassant 10 M$ de chiffre d'affaires annuel ; soumise à sa politique "
        "d'utilisation. L'encodeur de texte et les décodeurs proviennent du dépôt officiel Lightricks : connectez-vous à "
        "Hugging Face, acceptez la licence et ajoutez un jeton d'accès dans les Réglages.",

    # catalog.py: features
    "写歌 · 标准": "Chanson · Standard",
    "写歌 · 中文精唱": "Chanson · Chant chinois",
    "一句话写词": "Paroles à partir d'une phrase",
    "文字生成图片": "Texte vers image",
    "图片编辑": "Retouche d'image",
    "文字 / 图片生成视频": "Texte / image vers vidéo",
    "语音转文字": "Audio vers texte",
    "文字转语音 / 声音克隆": "Texte vers voix / clonage vocal",

    # shared progress labels (image, video, sdcpp)
    "正在加载模型": "Chargement du modèle",
    "正在绘制": "Génération en cours",
    "正在重新绘制": "Nouvelle génération en cours",
    "可以把清晰度调到 480p 或缩短时长后再试，": "Essayez en 480p ou avec une durée plus courte. ",
    "可以换成标准清晰度或更小的模型后再试，": "Essayez la qualité standard ou un modèle plus petit. ",
    "可以缩短歌曲时长后再试，": "Essayez une chanson plus courte. ",
    "显卡显存不够用了：这次生成需要的显存超过了显卡当前能提供的。{advice}也可以关掉游戏、视频等占用显卡的程序。":
        "Mémoire vidéo insuffisante : cette génération demande plus de VRAM que la carte n'en a de libre. {advice}"
        "Vous pouvez aussi fermer les jeux et applications vidéo qui sollicitent la carte graphique.",
    "电脑内存不够用了。{advice}也可以关掉一些正在运行的程序后再试。":
        "Mémoire vive insuffisante. {advice}Vous pouvez aussi fermer quelques applications en cours et réessayer.",
    "磁盘空间不足，结果没法保存。请清理一些空间后再试。":
        "Espace disque insuffisant pour enregistrer le résultat. Libérez de l'espace et réessayez.",
    "显卡驱动中途停止了响应。请重试一次；如果经常出现，建议更新显卡驱动或重启电脑。":
        "Le pilote graphique ne répond plus. Réessayez ; si cela se reproduit souvent, mettez à jour le pilote ou redémarrez l'ordinateur.",
    "没有找到可用的显卡加速。请安装显卡厂商的最新驱动（NVIDIA、AMD 或 Intel）后再试。":
        "Aucune accélération graphique disponible. Installez le dernier pilote du fabricant (NVIDIA, AMD ou Intel) et réessayez.",
    "这台电脑的处理器暂时不支持这个功能，我们正在适配。":
        "Le processeur de cet ordinateur ne prend pas encore en charge cette fonction ; nous y travaillons.",
    "这次生成没有成功，可能是电脑资源暂时紧张。请再试一次；如果仍然失败，点“复制错误详情”发给我们。":
        "La génération a échoué, probablement par manque temporaire de ressources. Réessayez ; si le problème persiste, "
        "cliquez sur « Copier les détails de l'erreur » et envoyez-les-nous.",
    "本地引擎长时间没有响应，已停止。请重试；如果仍然失败，请复制错误详情反馈给我们":
        "Le moteur local n'a pas répondu pendant trop longtemps et a été arrêté. Réessayez ; si le problème persiste, "
        "copiez les détails de l'erreur et envoyez-les-nous.",
    "生成的图片是空白的，请换个提示词或改用标准清晰度再试":
        "L'image générée est vide. Essayez un autre prompt ou la qualité standard.",
    "正在解码": "Décodage",

    # engines/image.py
    "请先描述你想要的画面": "Décrivez d'abord l'image souhaitée.",
    "图片模型未安装，请在设置里下载": "Modèle d'image non installé. Téléchargez-le dans les Réglages.",
    "生成完成，但没有找到图片": "Génération terminée, mais aucune image n'a été trouvée.",
    "请描述想怎么修改这张图": "Décrivez comment vous souhaitez modifier cette image.",
    "图片编辑模型未安装，请在设置里下载": "Modèle de retouche d'image non installé. Téléchargez-le dans les Réglages.",
    "编辑 · {text}": "Retouche · {text}",
    "编辑完成，但没有找到图片": "Retouche terminée, mais aucune image n'a été trouvée.",

    # engines/video.py
    "正在理解描述": "Analyse de la description",
    "正在加载视频模型": "Chargement du modèle vidéo",
    "正在生成画面与声音": "Génération de l'image et du son",
    "正在解码视频": "Décodage de la vidéo",
    "正在合成视频与声音": "Assemblage de la vidéo et du son",
    "请描述想看到的画面和动作": "Décrivez la scène et le mouvement souhaités.",
    "视频生成需要 24 GB 以上内存，这台电脑暂不支持":
        "La génération vidéo nécessite au moins 24 Go de mémoire. Cet ordinateur n'est pas encore pris en charge.",
    "视频模型未安装，请在设置里下载": "Modèle vidéo non installé. Téléchargez-le dans les Réglages.",
    "正在补充镜头描述": "Enrichissement de la description du plan",
    "动起来 · {text}": "Animation · {text}",
    "生成完成，但没有找到视频": "Génération terminée, mais aucune vidéo n'a été trouvée.",

    # engines/llm.py
    "写作助手模型未安装，请在设置里下载后再试，或切换到“我的歌词”模式":
        "Modèle d'assistant d'écriture non installé. Téléchargez-le dans les Réglages ou passez en mode « Mes paroles ».",
    "歌词生成失败，请换个描述再试一次": "Impossible de générer les paroles. Essayez une autre description.",

    # engines/music.py
    "本地新作": "Nouvelle chanson",
    "请先输入歌曲描述或歌词": "Saisissez d'abord une description de chanson ou des paroles.",
    "正在写歌词": "Écriture des paroles",
    "纯音乐 · {text}": "Instrumental · {text}",
    "音乐模型未安装，请在设置里下载": "Modèle musical non installé. Téléchargez-le dans les Réglages.",
    "正在规划旋律与结构": "Planification de la mélodie et de la structure",
    "正在生成演唱与编曲": "Génération du chant et de l'arrangement",
    "正在完成混音": "Finalisation du mixage",
    "生成完成，但没有找到音频文件": "Génération terminée, mais aucun fichier audio n'a été trouvé.",
    "正在完成音频文件": "Finalisation du fichier audio",
    "请先生成一首可用的歌曲": "Générez d'abord une chanson.",
    "歌曲": "Chanson",
    "{title} · 动效视频": "{title} · Vidéo animée",

    # engines/media.py
    "正在渲染声音动效画面": "Rendu de l'animation audio",

    # engines/speech.py
    "语音识别模型未安装，请在设置里下载": "Modèle de reconnaissance vocale non installé. Téléchargez-le dans les Réglages.",
    "{name} · 文字稿": "{name} · Transcription",
    "正在读取音频": "Lecture de l'audio",
    "没有检测到有效的音频": "Aucun audio exploitable détecté.",
    "正在切分语句": "Découpage en phrases",
    "没有检测到说话的声音": "Aucune voix détectée.",
    "正在识别文字": "Transcription en cours",
    "没有识别出文字": "Aucun texte reconnu.",
    "快速配音模型未安装，请在设置里下载": "Modèle de voix off rapide non installé. Téléchargez-le dans les Réglages.",
    "请输入要朗读的文字": "Saisissez le texte à lire.",
    "一次最多朗读 5000 字，请分段生成": "5 000 caractères maximum par génération. Divisez le texte en plusieurs parties.",
    "配音 · {text}": "Voix off · {text}",
    "正在朗读": "Synthèse vocale en cours",
    "配音模型未安装，请在设置里下载": "Modèle de voix off non installé. Téléchargez-le dans les Réglages.",
    "正在准备音色": "Préparation de la voix",
    "正在分析参考声音": "Analyse de la voix de référence",
    "参考录音太短，请提供 5 到 20 秒的清晰人声":
        "L'enregistrement de référence est trop court. Fournissez 5 à 20 secondes de voix claire.",
    "生成完成，但没有找到音频": "Génération terminée, mais aucun fichier audio n'a été trouvé.",

    # Model picker (catalog.TASKS)
    "画质细腻，中英文字写得最准": "Rendu fin ; texte chinois et anglais le plus précis",
    "速度最快，适合快速出草图，写字较弱": "Le plus rapide, idéal pour les esquisses ; moins précis pour le texte",
    "质感和细节更好，适合人像和写实场景": "Meilleures textures et détails ; adapté aux portraits et scènes réalistes",
    "改图最准，原图细节保留最好": "Retouches les plus précises ; préserve le mieux les détails d'origine",
    "速度快，16 GB 电脑也能用": "Rapide ; fonctionne aussi sur un ordinateur 16 Go",
    "文字或图片生成带声音的短视频，画面稳定": "Courtes vidéos sonores à partir de texte ou d'image ; mouvement stable",
    "速度快、风格多，可以设定时长，中英文都能唱": "Rapide, styles variés, durée réglable ; chante en chinois et en anglais",
    "中文咬字最准，时长跟随歌词（仅限非商用）": "Diction chinoise la plus précise ; durée selon les paroles (non commercial uniquement)",
    "准确又快，支持普通话、英语等多种语言": "Précis et rapide ; prend en charge le mandarin, l'anglais et bien d'autres langues",
    "方言和口音识别更稳，速度稍慢": "Plus fiable sur les dialectes et accents ; un peu plus lent",
    "速度极快，适合很长的录音": "Ultra-rapide ; idéal pour les longs enregistrements",
    "速度最快，中文预设音色；遇到英文自动换用 Qwen3-TTS":
        "Le plus rapide, voix chinoises prédéfinies ; bascule automatiquement sur Qwen3-TTS pour l'anglais",
    "更自然，支持中英混读和声音克隆": "Plus naturel ; mélange chinois-anglais et clonage vocal",
    "约 40 秒": "env. 40 s",
    "约 15 秒": "env. 15 s",
    "Qwen-Image 2.1 Turbo": "Qwen-Image 2.1 Turbo",
    "画质最高，光影和细节最真实，书法字最好（较慢，仅限非商用）":
        "Qualité maximale : lumière et détails les plus réalistes, meilleure calligraphie (plus lent, non commercial uniquement)",
    "约 2 分钟": "env. 2 min",
    "Qwen-Image 2.1 采用通义千问研究许可证：仅限研究和非商业用途。":
        "Qwen-Image 2.1 utilise la licence de recherche Qwen : recherche et usage non commercial uniquement.",
    "约 20 秒": "env. 20 s",
    "约 1 分钟": "env. 1 min",
    "5 秒视频约 2 分钟": "env. 2 min pour 5 s de vidéo",
    "1 分钟歌曲约 40 秒": "env. 40 s pour 1 min de chanson",
    "1 小时录音约 3 分钟": "env. 3 min par heure d'audio",
    "1 小时录音约 5 分钟": "env. 5 min par heure d'audio",
    "1 小时录音约 1 分钟": "env. 1 min par heure d'audio",
    "几秒": "quelques secondes",
    "十几秒": "10–20 s",

    # Prompt polishing
    "先写一句想法，再让写作助手润色": "Écrivez d'abord une idée, puis laissez l'assistant d'écriture l'affiner.",
    "正在润色": "Amélioration en cours",
    "润色失败，请重试": "Échec de l'amélioration. Veuillez réessayer.",

    # 0.2.0
    "有任务或下载正在进行，请完成后再更改模型位置":
        "Une tâche ou un téléchargement est en cours. Attendez la fin avant de changer l’emplacement des modèles.",
    "HTDemucs（分轨）":
        "HTDemucs (pistes séparées)",
    "把歌曲分成人声、鼓、贝斯和其他乐器":
        "Sépare une chanson en voix, batterie, basse et autres instruments",
    "1 分钟歌曲约 20 秒":
        "environ 20 s par minute de musique",
    "速度快、风格多，可以设定时长，中文、英文、法文都能唱":
        "Rapide, nombreux styles, durée réglable ; chante en chinois, anglais et français",
    "更自然，支持法语、中英混读和声音克隆":
        "Plus naturel ; français, chinois-anglais mélangés et clonage de voix",
    "分轨模型未安装，请在设置里下载":
        "Le modèle de séparation de pistes n'est pas installé. Téléchargez-le dans les paramètres.",
    "分轨 · {name}":
        "Pistes · {name}",
    "正在加载分轨模型":
        "Chargement du modèle de séparation",
    "正在分离人声与乐器":
        "Séparation des voix et des instruments",
    "正在输出各条音轨":
        "Exportation des pistes séparées",
    "正在合成伴奏":
        "Mixage de l'accompagnement",
    "分轨完成，但没有找到音轨文件":
        "La séparation est terminée, mais aucun fichier de piste n'a été trouvé.",
    "低沉男声 · 法语":
        "Homme, grave · Français",
    "年轻男声 · 法语":
        "Homme, jeune · Français",
    "柔和女声 · 法语":
        "Femme, douce · Français",
    "专业女声 · 法语":
        "Femme, pro · Français",
    "纪录片旁白 · 法语":
        "Documentaire · Français",
    "电视主持 · 法语":
        "Présentatrice TV · Français",
    "中文音色暂不支持朗读法语，请改选法语音色或使用自己的录音":
        "Les voix chinoises ne prennent pas en charge le français. Choisissez une voix française ou utilisez votre propre enregistrement.",
    "极速模型暂不支持该语言，请在设置里下载标准或高精度语音识别模型":
        "Le modèle rapide ne prend pas en charge cette langue. Téléchargez le modèle standard ou haute précision dans les paramètres.",
    "法语参考音频文件缺失":
        "Le fichier audio de référence français est introuvable.",

    # 0.2.0
    "换场景、换衣服时人物最像本人，适合保持角色一致":
        "Garde le mieux la ressemblance d’une personne dans de nouvelles scènes et tenues ; idéal pour des personnages cohérents",
    "独立显卡约 1 分钟": "env. 1 min avec une carte graphique",
    "Mac 上较慢：M2 约 20 分钟，芯片越强越快":
        "plus lent sur Mac : env. 20 min sur M2, moins sur les puces plus rapides",

    # 0.2.0
    "Qwen3-ForcedAligner（字幕精确对齐）":
        "Qwen3-ForcedAligner (sous-titres précis)",

    # 0.2.0
    "{name} · 重做":
        "{name} · Retouche",
    "请指定有效的重做起止时间":
        "Veuillez indiquer un début et une fin valides.",
    "开始时间不能小于 0 秒":
        "Le début ne peut pas être inférieur à 0 seconde.",
    "结束时间必须大于开始时间":
        "La fin doit être postérieure au début.",
    "选段时长不能少于 3 秒":
        "Le passage sélectionné doit durer au moins 3 secondes.",
    "选段时长不能超过 60 秒":
        "Le passage sélectionné ne peut pas dépasser 60 secondes.",
    "结束时间不能超过歌曲总时长":
        "La fin ne peut pas dépasser la durée du morceau.",
    "音频时长不足 3 秒，无法选段重做":
        "L'audio dure moins de 3 secondes et ne peut pas être retouché.",
    "正在分析原曲选段":
        "Analyse du passage d'origine",
    "正在重做选段":
        "Retouche du passage sélectionné",
    "正在衔接原曲":
        "Raccordement avec l'audio d'origine",
    "正在精确对齐字幕":
        "Alignement précis des sous-titres",
    "找不到原始转写作品":
        "Transcription d'origine introuvable.",
    "请输入修改后的文字":
        "Saisissez le texte modifié.",
    "文字稿":
        "Transcription",
    "正在重新对齐字幕":
        "Mise à jour des sous-titres",
    "找不到原始字幕时间信息":
        "Minutage des sous-titres d'origine introuvable.",
    "音频":
        "Audio",
    "去配乐模型未安装，请在设置里下载":
        "Modèle de suppression musicale non installé. Téléchargez-le dans les Réglages.",
    "去配乐 · {name}":
        "Voix seule · {name}",
    "正在加载人声分离模型":
        "Chargement du modèle d'isolation vocale",
    "正在分离人声与背景音":
        "Séparation de la voix et de l'arrière-plan",
    "正在输出音频":
        "Écriture des fichiers audio",
    "去配乐完成，但没有找到音轨文件":
        "L'isolation vocale est terminée, mais les pistes audio sont introuvables.",
    "正在合成背景音":
        "Mixage de l'arrière-plan",
    "正在合成视频":
        "Assemblage de la vidéo avec la voix isolée",

    # 0.2.0
    "没有检测到说话的声音。如果是歌曲，或背景音乐很大，请先用“去配乐”提取人声，再转写":
        "Aucune voix détectée. Pour une chanson ou une musique de fond forte, utilisez d’abord « Voix seule », puis transcrivez le résultat.",

    # 0.2.0
    "FunASR 模型许可证：可以自由使用，使用和分享时须注明来源与作者，并保留模型名称。":
        "Licence FunASR : utilisation libre ; citez la source et les auteurs et conservez le nom du modèle lors de l’utilisation ou du partage.",

    # 0.2.0
    "FLUX Kommunity 许可证：年收入低于 500 万美元的个人和公司可以商用生成的作品；公开发布前请自行审核内容，并按当地法律标注 AI 生成。This FLUX Model is licensed by Black Forest Labs Inc. under the FLUX Kommunity License. Copyright Black Forest Labs Inc.":
        "Licence FLUX Kommunity : usage commercial des résultats autorisé si votre chiffre d’affaires annuel est inférieur à 5 millions de dollars US. Vérifiez les résultats avant publication et signalez le contenu généré par IA lorsque la loi l’exige. This FLUX Model is licensed by Black Forest Labs Inc. under the FLUX Kommunity License. Copyright Black Forest Labs Inc.",
    "Magenta RealTime 3 采用 CC BY 4.0：可以商用，发布作品时请注明使用了 Google Magenta RealTime 3。":
        "Magenta RealTime 3 est sous CC BY 4.0 : usage commercial autorisé ; mentionnez Google Magenta RealTime 3 lors de la publication.",
    "人物最像本人，速度也快，换场景、换衣服首选":
        "Ressemblance la plus fidèle, et rapide ; premier choix pour changer de scène ou de tenue",
    "独立显卡约 15 秒":
        "env. 15 s avec une carte graphique",
    "人物相似度高，没有收入限制，可以放心商用":
        "Très bonne ressemblance ; usage commercial sans plafond de revenus",
    "M2 约 5 分钟，芯片越强越快":
        "env. 5 min sur M2, moins sur les puces plus rapides",
    "给人声或乐器录音配上鼓、贝斯和其他乐器":
        "Ajoute batterie, basse et autres instruments à un enregistrement de voix ou d’instrument",
    "1 分钟录音约半分钟":
        "env. 30 s par minute d’audio",
    "七种语言配音，用一句话描述就能设计音色":
        "Voix off en sept langues ; créez une voix en la décrivant",
    "显存 10 GB 左右的显卡也能生成，速度快，画面稳定，成片无声":
        "Fonctionne avec une carte d’environ 10 Go ; rapide et stable, vidéos sans son",
    "5 秒视频约 40 秒":
        "env. 40 s pour 5 s de vidéo",

    # 0.2.0
    "正在生成画面":
        "Génération de la vidéo",
    "正在导出视频":
        "Exportation de la vidéo",
    "{name} · 配伴奏":
        "{name} · Accompagnement",
    "配伴奏模型未安装，请在设置里下载":
        "Le modèle d'accompagnement n'est pas installé. Téléchargez-le dans les Paramètres.",
    "请至少选择一种伴奏乐器":
        "Veuillez sélectionner au moins un instrument d'accompagnement.",
    "录音时长不足 3 秒，无法配伴奏":
        "L'enregistrement dure moins de 3 secondes et ne peut pas être accompagné.",
    "录音时长超过 5 分钟，请截取后再试":
        "L'enregistrement dépasse 5 minutes. Veuillez le raccourcir puis réessayer.",
    "正在加载配伴奏模型":
        "Chargement du modèle d'accompagnement",
    "正在生成伴奏":
        "Génération de l'accompagnement",
    "正在混合原声与伴奏":
        "Mixage de l'original et de l'accompagnement",
    "请输入音色描述":
        "Décrivez d’abord la voix souhaitée.",
    "音色描述最多 200 字":
        "La description de la voix ne peut pas dépasser 200 caractères.",
    "Ming 3.0 配音模型未安装，请在设置里下载":
        "Le modèle vocal Ming 3.0 n’est pas installé. Téléchargez-le dans les réglages.",
    "Ming 3.0 暂不支持该语言，请改用 Qwen3-TTS":
        "Ming 3.0 ne prend pas encore en charge cette langue. Utilisez Qwen3-TTS à la place.",
    "正在拼接音频":
        "Assemblage des segments audio",

    # 0.2.0
    "法语音色朗读中文需要 Ming 3.0，请在设置里下载，或改选中文音色":
        "Pour lire du chinois avec une voix française, téléchargez Ming 3.0 dans les Réglages ou choisissez une voix chinoise.",
    "1 分钟录音：M2 约 3 分钟，芯片越强越快":
        "par minute d’audio : env. 3 min sur M2, moins sur les puces plus rapides",
}
