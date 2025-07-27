document.addEventListener('DOMContentLoaded', () => {
    // --- DOM Elements ---
    const queryForm = document.getElementById('query-form');
    const topicInput = document.getElementById('topic-input');
    const submitButton = document.getElementById('submit-button');
    const queryStatus = document.getElementById('query-status');

    const sortSelect = document.getElementById('sort-select');
    const briefingsList = document.getElementById('briefings-list');
    const loadStatus = document.getElementById('load-status');
    const latestBriefingSection = document.getElementById('latest-briefing-section');

    const paginationControls = document.getElementById('pagination-controls');
    const prevButton = document.getElementById('prev-button');
    const nextButton = document.getElementById('next-button');
    const pageInfo = document.getElementById('page-info');

    // --- State ---
    let allBriefings = [];
    let historicalBriefings = [];
    let currentPage = 0;

    const API_BASE_URL = '/api/v1';

    /**
     * Shows a status message.
     * @param {HTMLElement} element - The status message element.
     * @param {string} message - The message to display.
     * @param {string} type - 'success' or 'error'.
     */
    const showStatusMessage = (element, message, type) => {
        element.textContent = message;
        element.className = `status-message ${type}`;
    };

    /**
     * Fetches and displays briefings.
     */
    const fetchBriefings = async () => {
        briefingsList.innerHTML = '<div class="skeleton-loader"></div>';
        latestBriefingSection.innerHTML = '<div class="skeleton-loader"></div>';
        showStatusMessage(loadStatus, '', '');
        paginationControls.style.display = 'none';

        const sortBy = sortSelect.value;
        const order = 'desc';

        try {
            const response = await fetch(`${API_BASE_URL}/briefings?sort_by=${sortBy}&order=${order}`);
            if (!response.ok) {
                throw new Error(`HTTP error! status: ${response.status}`);
            }
            allBriefings = await response.json();

            renderLatestBriefing();

            // Use all briefings for the paginated historical view
            historicalBriefings = allBriefings;
            currentPage = 0;
            
            if (historicalBriefings.length > 0) {
               renderHistoricalBriefing();
            } else {
               briefingsList.innerHTML = '';
               showStatusMessage(loadStatus, '暂无历史简报。', 'success');
            }

        } catch (error) {
            console.error('获取简报失败:', error);
            showStatusMessage(loadStatus, '无法加载历史简报，请稍后重试。', 'error');
            briefingsList.innerHTML = '';
            latestBriefingSection.innerHTML = '';
        }
    };

    /**
     * Renders the single latest briefing at the top.
     */
    const renderLatestBriefing = () => {
        latestBriefingSection.innerHTML = '';
        if (allBriefings.length === 0) {
            // If you want to show a message in the latest section when it's empty
            latestBriefingSection.innerHTML = '<p>暂无最新洞察。</p>';
            return;
        }

        // Find the briefing with the most recent date
        const latestBriefing = [...allBriefings].sort((a, b) => new Date(b.generation_date) - new Date(a.generation_date))[0];

        const card = document.createElement('article');
        card.className = 'briefing-card latest';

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
     * Renders the historical briefing for the current page.
     */
    const renderHistoricalBriefing = () => {
        briefingsList.innerHTML = '';
        if (historicalBriefings.length === 0) {
            showStatusMessage(loadStatus, '暂无历史简报。', 'success');
            paginationControls.style.display = 'none';
            return;
        }

        const briefing = historicalBriefings[currentPage];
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
        updatePaginationControls();
    };
    
    /**
     * Updates the pagination controls' state (buttons, page info).
     */
    const updatePaginationControls = () => {
        if (historicalBriefings.length <= 1) {
            paginationControls.style.display = 'none';
            return;
        }
        
        paginationControls.style.display = 'flex';
        pageInfo.textContent = `第 ${currentPage + 1} / ${historicalBriefings.length} 篇`;
        
        prevButton.disabled = currentPage === 0;
        nextButton.disabled = currentPage === historicalBriefings.length - 1;
    };

    /**
     * Handles the form submission for a new topic query.
     * @param {Event} event - The form submission event.
     */
    const handleQuerySubmit = async (event) => {
        event.preventDefault();
        const topic = topicInput.value.trim();
        if (!topic) return;

        submitButton.disabled = true;
        submitButton.textContent = '分析中...';
        showStatusMessage(queryStatus, '', '');

        try {
            const response = await fetch(`${API_BASE_URL}/reports`, {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                },
                body: JSON.stringify({ topic }),
            });

            if (!response.ok) {
                const errorData = await response.json().catch(() => ({ detail: '请求失败，请检查网络或联系管理员。' }));
                throw new Error(errorData.detail || 'An unknown error occurred.');
            }

            const result = await response.json();
            showStatusMessage(queryStatus, result.message || '请求已成功提交。', 'success');
            topicInput.value = '';

        } catch (error) {
            console.error('提交主题失败:', error);
            showStatusMessage(queryStatus, error.message, 'error');
        } finally {
            submitButton.disabled = false;
            submitButton.textContent = '生成分析报告';
        }
    };

    // --- Event Listeners ---
    queryForm.addEventListener('submit', handleQuerySubmit);
    
    sortSelect.addEventListener('change', fetchBriefings);

    prevButton.addEventListener('click', () => {
        if (currentPage > 0) {
            currentPage--;
            renderHistoricalBriefing();
        }
    });

    nextButton.addEventListener('click', () => {
        if (currentPage < historicalBriefings.length - 1) {
            currentPage++;
            renderHistoricalBriefing();
        }
    });

    // --- Initial Load ---
    fetchBriefings();
});