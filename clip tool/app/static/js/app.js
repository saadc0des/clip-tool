document.addEventListener('DOMContentLoaded', () => {
    // DOM Elements
    const ytUrlInput = document.getElementById('yt-url-input');
    const analyzeBtn = document.getElementById('analyze-btn');
    const videoInfoBox = document.getElementById('video-info-box');
    const infoThumb = document.getElementById('info-thumb');
    const infoTitle = document.getElementById('info-title');
    const infoUploader = document.getElementById('info-uploader');
    const infoDuration = document.getElementById('info-duration');
    const infoEstTime = document.getElementById('info-est-time');

    const progressBox = document.getElementById('progress-box');
    const progressStatusText = document.getElementById('progress-status-text');
    const progressFill = document.getElementById('progress-fill');

    const candidatesContainer = document.getElementById('candidates-container');
    const renderSelectedBtn = document.getElementById('render-selected-btn');
    const selectedCountSpan = document.getElementById('selected-count');

    const exportsContainer = document.getElementById('exports-container');
    const refreshExportsBtn = document.getElementById('refresh-exports-btn');

    const quotaBtn = document.getElementById('quota-btn');
    const quotaModal = document.getElementById('quota-modal');
    const quotaStatsBody = document.getElementById('quota-stats-body');

    const settingsBtn = document.getElementById('settings-btn');
    const settingsModal = document.getElementById('settings-modal');
    const geminiKeyInput = document.getElementById('gemini-key-input');
    const groqKeyInput = document.getElementById('groq-key-input');
    const saveSettingsBtn = document.getElementById('save-settings-btn');

    // App State
    let currentVideoId = null;
    let currentClips = [];
    let selectedClipIds = new Set();
    let apiKey = localStorage.getItem('gemini_api_key') || '';
    let groqApiKey = localStorage.getItem('groq_api_key') || '';

    geminiKeyInput.value = apiKey;
    groqKeyInput.value = groqApiKey;

    // WebSocket Connection for Live Progress
    const wsProtocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
    const socket = new WebSocket(`${wsProtocol}//${window.location.host}/ws/progress`);

    socket.onmessage = (event) => {
        const data = JSON.parse(event.data);
        if (data.status) {
            progressBox.classList.remove('hidden');
            progressStatusText.innerText = data.message || 'Processing...';

            if (data.status === 'downloading') setProgress(20);
            else if (data.status === 'transcribing') setProgress(45);
            else if (data.status === 'scoring') setProgress(70);
            else if (data.status === 'rendering') setProgress(85);
            else if (data.status === 'completed') setProgress(100);
        }
    };

    function setProgress(pct) {
        progressFill.style.width = `${pct}%`;
        if (pct >= 100) {
            setTimeout(() => progressBox.classList.add('hidden'), 2000);
        }
    }

    // 1. Analyze YouTube URL
    analyzeBtn.addEventListener('click', async () => {
        const url = ytUrlInput.value.trim();
        if (!url) {
            alert('Please paste a valid YouTube URL first.');
            return;
        }

        analyzeBtn.disabled = true;
        analyzeBtn.innerHTML = '<i class="fa-solid fa-spinner fa-spin"></i> Analyzing...';
        progressBox.classList.remove('hidden');
        setProgress(10);

        try {
            // First validate video info
            const validateRes = await fetch('/api/validate', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ url })
            });

            const infoData = await validateRes.json();
            if (!validateRes.ok) {
                alert(`Error: ${infoData.detail || 'Invalid URL'}`);
                resetAnalyzeState();
                return;
            }

            // Display Info Box
            currentVideoId = infoData.video_id;
            infoThumb.src = infoData.thumbnail;
            infoTitle.innerText = infoData.title;
            infoUploader.innerText = infoData.uploader;
            infoDuration.innerText = infoData.duration_formatted;
            infoEstTime.innerText = `Est: ${infoData.estimated_processing_time}`;
            videoInfoBox.classList.remove('hidden');

            // Now run full pipeline analysis
            const analyzeRes = await fetch('/api/analyze', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ url, api_key: apiKey })
            });

            const result = await analyzeRes.json();
            if (!analyzeRes.ok) {
                alert(`Analysis Error: ${result.detail}`);
                resetAnalyzeState();
                return;
            }

            currentClips = result.clips || [];
            renderCandidateClips(currentClips);

        } catch (err) {
            alert(`Network or Server error: ${err.message}`);
        } finally {
            resetAnalyzeState();
        }
    });

    function resetAnalyzeState() {
        analyzeBtn.disabled = false;
        analyzeBtn.innerHTML = '<i class="fa-solid fa-wand-magic-sparkles"></i> Analyze & Find Clips';
    }

    // 2. Render Candidate Clips List
    function renderCandidateClips(clips) {
        if (!clips || clips.length === 0) {
            candidatesContainer.innerHTML = `
                <div class="empty-state">
                    <i class="fa-solid fa-face-frown"></i>
                    <p>No clips matched the high-quality viral threshold (Score 70+). Try another video!</p>
                </div>`;
            renderSelectedBtn.classList.add('hidden');
            return;
        }

        selectedClipIds.clear();
        candidatesContainer.innerHTML = '';

        clips.forEach((clip) => {
            const card = document.createElement('div');
            card.className = 'clip-card';
            card.id = `candidate-${clip.id}`;

            const isDup = clip.is_duplicate;
            const dupBadge = isDup ? `<span class="badge badge-purple"><i class="fa-solid fa-copy"></i> Overlaps Export</span>` : '';

            card.innerHTML = `
                <div class="clip-header">
                    <div class="clip-title-group">
                        <label style="display:flex; align-items:center; gap:8px; cursor:pointer;">
                            <input type="checkbox" class="clip-select-cb" data-id="${clip.id}">
                            <h3>${clip.title}</h3>
                        </label>
                        <p class="clip-hook">Hook: "${clip.hook || 'Opening phrase'}"</p>
                    </div>
                    <div style="display:flex; gap:8px; align-items:center;">
                        ${dupBadge}
                        <div class="score-badge"><i class="fa-solid fa-fire"></i> ${clip.score}/100</div>
                    </div>
                </div>

                <p class="clip-reasoning">${clip.reasoning}</p>

                <div class="clip-controls">
                    <div class="time-inputs">
                        <span><i class="fa-solid fa-clock"></i> Start:</span>
                        <input type="number" step="0.5" value="${clip.start_time}" class="start-input" data-id="${clip.id}">
                        <span>End:</span>
                        <input type="number" step="0.5" value="${clip.end_time}" class="end-input" data-id="${clip.id}">
                        <span>(${clip.duration}s)</span>
                    </div>

                    <button class="btn btn-primary btn-sm render-single-btn" data-id="${clip.id}">
                        <i class="fa-solid fa-scissors"></i> Render Clip
                    </button>
                </div>
            `;

            candidatesContainer.appendChild(card);
        });

        // Event listeners for checkboxes
        document.querySelectorAll('.clip-select-cb').forEach(cb => {
            cb.addEventListener('change', (e) => {
                const id = e.target.dataset.id;
                if (e.target.checked) selectedClipIds.add(id);
                else selectedClipIds.delete(id);

                selectedCountSpan.innerText = selectedClipIds.size;
                if (selectedClipIds.size > 0) renderSelectedBtn.classList.remove('hidden');
                else renderSelectedBtn.classList.add('hidden');
            });
        });

        // Event listeners for single render buttons
        document.querySelectorAll('.render-single-btn').forEach(btn => {
            btn.addEventListener('click', (e) => {
                const clipId = e.currentTarget.dataset.id;
                renderClipById(clipId);
            });
        });
    }

    // 3. Render Selected Clips
    async function renderClipById(clipId) {
        const clip = currentClips.find(c => c.id === clipId);
        if (!clip) return;

        const card = document.getElementById(`candidate-${clipId}`);
        const startVal = parseFloat(card.querySelector('.start-input').value) || clip.start_time;
        const endVal = parseFloat(card.querySelector('.end-input').value) || clip.end_time;

        const renderBtn = card.querySelector('.render-single-btn');
        renderBtn.disabled = true;
        renderBtn.innerHTML = '<i class="fa-solid fa-spinner fa-spin"></i> Rendering...';

        try {
            const res = await fetch('/api/render', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    video_id: currentVideoId,
                    clip_id: clip.id,
                    title: clip.title,
                    start_time: startVal,
                    end_time: endVal,
                    hook: clip.hook,
                    reasoning: clip.reasoning,
                    score: clip.score,
                    remove_silence: true,
                    enable_subtitles: true,
                    api_key: apiKey
                })
            });

            const data = await res.json();
            if (!res.ok) {
                alert(`Render Error: ${data.detail}`);
                return;
            }

            renderBtn.innerHTML = '<i class="fa-solid fa-check"></i> Exported!';
            fetchAndRenderExports();

        } catch (err) {
            alert(`Render failed: ${err.message}`);
            renderBtn.disabled = false;
            renderBtn.innerHTML = '<i class="fa-solid fa-scissors"></i> Render Clip';
        }
    }

    renderSelectedBtn.addEventListener('click', async () => {
        for (let clipId of selectedClipIds) {
            await renderClipById(clipId);
        }
    });

    // 4. Fetch & Render Ready-to-Post Exports Panel
    async function fetchAndRenderExports() {
        try {
            const res = await fetch('/api/exports');
            const exports = await res.json();

            if (!exports || exports.length === 0) {
                exportsContainer.innerHTML = `
                    <div class="empty-state">
                        <i class="fa-solid fa-video-slash"></i>
                        <p>Rendered clips will appear here ready for manual review and upload.</p>
                    </div>`;
                return;
            }

            exportsContainer.innerHTML = '';
            exports.forEach((item) => {
                const card = document.createElement('div');
                card.className = 'export-item';
                card.innerHTML = `
                    <div class="export-layout">
                        <div class="video-container">
                            <video src="${item.video_url}" controls poster="${item.thumbnail_url}"></video>
                        </div>
                        <div class="export-details">
                            <h3>${item.title}</h3>
                            
                            <div class="caption-box">
                                <strong>Human-Sounding Caption:</strong><br>
                                <span class="caption-text">${item.human_caption}</span>
                                <button class="copy-btn" onclick="navigator.clipboard.writeText('${item.human_caption.replace(/'/g, "\\'")}')">
                                    <i class="fa-solid fa-copy"></i> Copy
                                </button>
                            </div>

                            <div class="meta-tabs">
                                <button class="tab-btn active" data-tab="yt-${item.clip_id}">YouTube Shorts</button>
                                <button class="tab-btn" data-tab="ig-${item.clip_id}">Instagram Reels</button>
                                <button class="tab-btn" data-tab="tt-${item.clip_id}">TikTok</button>
                            </div>

                            <div id="yt-${item.clip_id}" class="tab-content">
                                <strong>Title:</strong> ${item.youtube_shorts?.title || item.title}<br>
                                <strong>Tags:</strong> ${(item.youtube_shorts?.tags || []).join(', ')}
                            </div>
                            <div id="ig-${item.clip_id}" class="tab-content hidden">
                                <strong>Hashtags:</strong> ${(item.instagram_reels?.hashtags || []).join(' ')}
                            </div>
                            <div id="tt-${item.clip_id}" class="tab-content hidden">
                                <strong>TikTok Caption:</strong> ${item.tiktok?.caption || ''}<br>
                                <strong>Tags:</strong> ${(item.tiktok?.hashtags || []).join(' ')}
                            </div>
                        </div>
                    </div>
                `;
                exportsContainer.appendChild(card);
            });

            // Add Tab Switching Handlers
            document.querySelectorAll('.tab-btn').forEach(btn => {
                btn.addEventListener('click', (e) => {
                    const targetTabId = e.currentTarget.dataset.tab;
                    const parent = e.currentTarget.closest('.export-details');
                    
                    parent.querySelectorAll('.tab-btn').forEach(b => b.classList.remove('active'));
                    parent.querySelectorAll('.tab-content').forEach(c => c.classList.add('hidden'));

                    e.currentTarget.classList.add('active');
                    const targetContent = parent.querySelector(`#${targetTabId}`);
                    if (targetContent) targetContent.classList.remove('hidden');
                });
            });

        } catch (err) {
            console.error('Failed to load exports:', err);
        }
    }

    refreshExportsBtn.addEventListener('click', fetchAndRenderExports);
    fetchAndRenderExports();

    // 5. Quota Tracker Modal
    quotaBtn.addEventListener('click', async () => {
        quotaModal.classList.remove('hidden');
        try {
            const res = await fetch('/api/quota');
            const data = await res.json();

            quotaStatsBody.innerHTML = `
                <div style="line-height: 1.8;">
                    <h4><i class="fa-solid fa-sparkles"></i> Google Gemini 2.5 Flash Free Tier</h4>
                    <p>Requests / Min: <strong>${data.gemini.rpm_used} / ${data.gemini.rpm_limit}</strong></p>
                    <p>Daily Calls Used: <strong>${data.gemini.rpd_used} / ${data.gemini.rpd_limit} (${data.gemini.percent_day}%)</strong></p>
                    <hr style="margin: 12px 0; border-color: var(--border-color);">
                    <h4><i class="fa-solid fa-bolt"></i> Groq Llama-3.3-70b Free Tier</h4>
                    <p>Requests / Min: <strong>${data.groq.rpm_used} / ${data.groq.rpm_limit}</strong></p>
                    <p>Daily Calls Used: <strong>${data.groq.rpd_used} / ${data.groq.rpd_limit} (${data.groq.percent_day}%)</strong></p>
                    <hr style="margin: 12px 0; border-color: var(--border-color);">
                    <h4><i class="fa-solid fa-infinity"></i> Faster-Whisper Local Transcriber</h4>
                    <p>Status: <strong>100% Free & Unlimited (Runs on Local CPU/GPU)</strong></p>
                </div>
            `;
        } catch (err) {
            quotaStatsBody.innerHTML = '<p>Error loading quota statistics.</p>';
        }
    });

    const historyBtn = document.getElementById('history-btn');
    const historyModal = document.getElementById('history-modal');
    const historyListBody = document.getElementById('history-list-body');

    // 6. History Feature
    if (historyBtn) {
        historyBtn.addEventListener('click', async () => {
            historyModal.classList.remove('hidden');
            try {
                const res = await fetch('/api/history');
                const historyData = await res.json();

                if (!historyData || historyData.length === 0) {
                    historyListBody.innerHTML = `
                        <div class="empty-state">
                            <i class="fa-solid fa-history"></i>
                            <p>No past video sessions found. Process a YouTube video to build history!</p>
                        </div>`;
                    return;
                }

                historyListBody.innerHTML = '';
                historyData.forEach(item => {
                    const row = document.createElement('div');
                    row.className = 'history-item';
                    row.style.cssText = 'display:flex; align-items:center; justify-space-between; gap:12px; padding:12px; border-bottom:1px solid var(--border-color);';
                    row.innerHTML = `
                        <img src="${item.thumbnail}" style="width:70px; height:45px; object-fit:cover; border-radius:6px;">
                        <div style="flex:1;">
                            <h4 style="font-size:14px; font-weight:600;">${item.title}</h4>
                            <p style="font-size:12px; color:var(--text-muted);">${item.uploader} • ${item.duration_formatted} • ${item.clips_count} clips</p>
                        </div>
                        <button class="btn btn-primary btn-sm reload-history-btn" data-id="${item.video_id}">
                            <i class="fa-solid fa-folder-open"></i> Load Clips
                        </button>
                    `;
                    historyListBody.appendChild(row);
                });

                document.querySelectorAll('.reload-history-btn').forEach(btn => {
                    btn.addEventListener('click', async (e) => {
                        const vidId = e.currentTarget.dataset.id;
                        const sessionRes = await fetch(`/api/history/${vidId}`);
                        if (sessionRes.ok) {
                            const sess = await sessionRes.json();
                            currentVideoId = sess.video_id;
                            currentClips = sess.clips || [];
                            
                            infoThumb.src = sess.thumbnail;
                            infoTitle.innerText = sess.title;
                            infoUploader.innerText = sess.uploader;
                            infoDuration.innerText = sess.duration_formatted;
                            infoEstTime.innerText = 'Cached Session';
                            videoInfoBox.classList.remove('hidden');

                            renderCandidateClips(currentClips);
                            historyModal.classList.add('hidden');
                        }
                    });
                });

            } catch (err) {
                historyListBody.innerHTML = '<p>Failed to load analysis history.</p>';
            }
        });
    }

    document.querySelectorAll('.modal-close').forEach(btn => {
        btn.addEventListener('click', () => {
            quotaModal.classList.add('hidden');
            settingsModal.classList.add('hidden');
            if (historyModal) historyModal.classList.add('hidden');
        });
    });

    // 7. Settings Modal
    settingsBtn.addEventListener('click', () => {
        settingsModal.classList.remove('hidden');
    });

    saveSettingsBtn.addEventListener('click', () => {
        apiKey = geminiKeyInput.value.trim();
        groqApiKey = groqKeyInput.value.trim();
        localStorage.setItem('gemini_api_key', apiKey);
        localStorage.setItem('groq_api_key', groqApiKey);
        settingsModal.classList.add('hidden');
        alert('Settings saved!');
    });
});
