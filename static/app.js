document.addEventListener('DOMContentLoaded', () => {
    const queryForm = document.getElementById('query-form');
    const topicInput = document.getElementById('topic-input');
    const submitButton = document.getElementById('submit-button');
    const queryStatus = document.getElementById('query-status');

    const sortSelect = document.getElementById('sort-select');
    const briefingsList = document.getElementById('briefings-list');
    const loadStatus = document.getElementById('load-status');
    const latestBriefingSection = document.getElementById('latest-briefing-section');

    const API_BASE_URL = '/api/v1';

    /**
     * 显示状态消息
     * @param {HTMLElement} element - The status message element
     * @param {string} message - The message to display
     * @param {string} type - 'success' or 'error'
     */
    const showStatusMessage = (element, message, type) => {
        element.textContent = message;
        element.className = `status-message ${type}`;
    };

    /**
     * 获取并显示简报
     */
    const fetchBriefings = async () => {
        briefingsList.innerHTML = '<div class="skeleton-loader"></div><div class="skeleton-loader"></div>'; // Show skeleton loaders
        latestBriefingSection.innerHTML = '<div class="skeleton-loader"></div>';
        loadStatus.textContent = '';
        loadStatus.className = 'status-message';

        const sortBy = sortSelect.value;
        const order = 'desc'; // Always descending for both options

        try {
            const response = await fetch(`${API_BASE_URL}/briefings?sort_by=${sortBy}&order=${order}`);
            if (!response.ok) {
                throw new Error(`HTTP error! status: ${response.status}`);
            }
            const briefings = await response.json();

            renderLatestBriefing(briefings);
            renderBriefings(briefings);

        } catch (error) {
            console.error('获取简报失败:', error);
            showStatusMessage(loadStatus, '无法加载历史简报，请稍后重试。', 'error');
            briefingsList.innerHTML = '';
            latestBriefingSection.innerHTML = '';
        }
    };

    /**
     * 渲染最新简报
     * @param {Array} briefings - Array of briefing objects
     */
    const renderLatestBriefing = (briefings) => {
        latestBriefingSection.innerHTML = ''; // Clear existing content
        if (briefings.length === 0) {
            return; // No briefings to render
        }

        // 确保总是拿到按日期最新的那一份
        const latestBriefing = [...briefings].sort((a, b) => new Date(b.generation_date) - new Date(a.generation_date))[0];

        const card = document.createElement('article');
        card.className = 'briefing-card latest'; // Add 'latest' class for special styling

        const formattedDate = new Date(latestBriefing.generation_date).toLocaleString('zh-CN');

        card.innerHTML = `
            <div class="card-header">
                <h2>最新洞察</h2>
                <span class="importance-badge">重要性: ${latestBriefing.importance_score}</span>
            </div>
            <p class="card-meta">发布于：${formattedDate}</p>
            <div class="card-content">
                <h4>时事简评</h4>
                <p>${latestBriefing.briefing_summary.replace(/\n/g, '<br>')}</p>
                <h4>未来关注点</h4>
                <p>${latestBriefing.briefing_focus.replace(/\n/g, '<br>')}</p>
            </div>
        `;
        latestBriefingSection.appendChild(card);
    };

    /**
     * 渲染简报列表
     * @param {Array} briefings - Array of briefing objects
     */
    const renderBriefings = (briefings) => {
        briefingsList.innerHTML = ''; // Clear existing content
        if (briefings.length === 0) {
            showStatusMessage(loadStatus, '暂无历史简报。', 'success');
            return;
        }

        briefings.forEach(briefing => {
            const card = document.createElement('article');
            card.className = 'briefing-card';

            const formattedDate = new Date(briefing.generation_date).toLocaleString('zh-CN');

            card.innerHTML = `
                <div class="card-header">
                    <h3>宏观分析简报</h3>
                    <span class="importance-badge">重要性: ${briefing.importance_score}</span>
                </div>
                <p class="card-meta">发布于：${formattedDate}</p>
                <div class="card-content">
                    <h4>时事简评</h4>
                    <p>${briefing.briefing_summary.replace(/\n/g, '<br>')}</p>
                    <h4>未来关注点</h4>
                    <p>${briefing.briefing_focus.replace(/\n/g, '<br>')}</p>
                </div>
            `;
            briefingsList.appendChild(card);
        });
    };

    /**
     * 处理主题查询表单提交
     * @param {Event} event - The form submission event
     */
    const handleQuerySubmit = async (event) => {
        event.preventDefault();
        const topic = topicInput.value.trim();
        if (!topic) return;

        submitButton.disabled = true;
        submitButton.textContent = '分析中...';
        queryStatus.textContent = '';
        queryStatus.className = 'status-message';

        try {
            const response = await fetch(`${API_BASE_URL}/reports`, {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                },
                body: JSON.stringify({ topic }),
            });

            if (!response.ok) {
                throw new Error(`HTTP error! status: ${response.status}`);
            }

            const result = await response.json();
            showStatusMessage(queryStatus, result.message || '请求已成功提交。', 'success');
            topicInput.value = '';

        } catch (error) {
            console.error('提交主题失败:', error);
            showStatusMessage(queryStatus, '请求失败，请检查网络或联系管理员。', 'error');
        } finally {
            submitButton.disabled = false;
            submitButton.textContent = '生成分析报告';
        }
    };

    // 初始化
    queryForm.addEventListener('submit', handleQuerySubmit);
    sortSelect.addEventListener('change', fetchBriefings);

    // 首次加载
    fetchBriefings();
});