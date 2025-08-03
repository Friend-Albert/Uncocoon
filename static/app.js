document.addEventListener('DOMContentLoaded', () => {
    // --- DOM Elements ---
    const themeSwitcher = document.getElementById('theme-switcher');
    const sortSelect = document.getElementById('sort-select');
    const briefingsList = document.getElementById('briefings-list');
    const loadStatus = document.getElementById('load-status');
    const latestBriefingSection = document.getElementById('latest-briefing-section');
    const trendsChartContainer = document.getElementById('trends-chart-container');
    const paginationControls = document.getElementById('pagination-controls');
    const prevButton = document.getElementById('prev-button');
    const nextButton = document.getElementById('next-button');
    const pageInfo = document.getElementById('page-info');

    // --- State ---
    let allBriefings = [];
    let historicalBriefings = [];
    let currentPage = 0;
    let trendsChart = null;
    let currentTheme = 'light';

    const API_BASE_URL = '/api/v1';

    const TRENDS_DEFAULT_LIMIT = 10;

    // --- Theme Management ---
    const applyTheme = (theme) => {
        document.body.classList.remove('light-theme', 'dark-theme');
        document.body.classList.add(`${theme}-theme`);
        currentTheme = theme;
        localStorage.setItem('theme', theme);
        // Re-render chart with the new theme
        if (trendsChart) {
            fetchAndRenderTrends(true); // Force re-render with new theme
        }
    };

    const toggleTheme = () => {
        const newTheme = currentTheme === 'light' ? 'dark' : 'light';
        applyTheme(newTheme);
    };

    const loadTheme = () => {
        const savedTheme = localStorage.getItem('theme');
        const systemPrefersDark = window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches;
        applyTheme(savedTheme || (systemPrefersDark ? 'dark' : 'light'));
    };

    // --- Chart Rendering ---
    const renderTrendsChart = (trends) => {
        if (!trendsChartContainer) return;
        if (!trends || trends.length === 0) {
            trendsChartContainer.innerHTML = '<p class="status-message">暂无热点趋势数据。</p>';
            return;
        }

        // Dispose the old chart instance if it exists
        if (trendsChart) {
            trendsChart.dispose();
        }

        trendsChart = echarts.init(trendsChartContainer, currentTheme === 'dark' ? 'dark' : null);

        const chartOption = {
            backgroundColor: 'transparent',
            tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' } },
            grid: { left: '3%', right: '4%', bottom: '3%', containLabel: true },
            xAxis: { type: 'value', boundaryGap: [0, 0.01] },
            yAxis: { 
                type: 'category', 
                data: trends.map(t => t.industry_name).reverse(),
                axisLabel: {
                    fontSize: 14, // 增大Y轴字体大小
                    fontWeight: 'bold'
                }
            },
            series: [{
                name: '热度分数',
                type: 'bar',
                data: trends.map(t => t.score).reverse(),
                itemStyle: {
                    borderRadius: [0, 5, 5, 0],
                    color: currentTheme === 'dark' 
                        ? new echarts.graphic.LinearGradient(1, 0, 0, 0, [{ offset: 0, color: '#3498db' }, { offset: 1, color: '#1a1a2e' }])
                        : '#3498db'
                },
                emphasis: {
                    itemStyle: {
                        color: '#e94560'
                    }
                }
            }]
        };
        trendsChart.setOption(chartOption);
        window.addEventListener('resize', () => trendsChart.resize());
    };

    const fetchAndRenderTrends = async (forceRerender = false) => {
        try {
            // Avoid re-fetching if we just want to re-render with a new theme
            if (!forceRerender || !trendsChart) {
                 const response = await fetch(`${API_BASE_URL}/trends?sort_by=score&limit=${TRENDS_DEFAULT_LIMIT}`);
                if (!response.ok) throw new Error(`HTTP error! status: ${response.status}`);
                const trends = await response.json();
                renderTrendsChart(trends);
            } else {
                // Get data from existing chart to re-render
                const existingData = trendsChart.getOption().series[0].data;
                const existingCategories = trendsChart.getOption().yAxis[0].data;
                const trends = existingCategories.map((industry_name, i) => ({ industry_name, score: existingData[i] })).reverse();
                renderTrendsChart(trends);
            }
        } catch (error) {
            console.error('获取趋势数据失败:', error);
            if(trendsChartContainer) trendsChartContainer.innerHTML = '<p class="status-message error">无法加载热点趋势图表。</p>';
        }
    };

    // --- Briefing Rendering (largely unchanged) ---
    const showBriefingStatus = (message, type) => {
        if (!loadStatus) return;
        loadStatus.textContent = message;
        loadStatus.className = `status-message ${type}`;
        loadStatus.style.display = message ? 'block' : 'none';
    };

    const fetchAndCacheBriefings = async () => {
        if(briefingsList) briefingsList.innerHTML = '<div class="skeleton-loader"></div>';
        if(latestBriefingSection) latestBriefingSection.innerHTML = '<div class="skeleton-loader"></div>';
        showBriefingStatus('', '');
        if(paginationControls) paginationControls.style.display = 'none';

        try {
            const response = await fetch(`${API_BASE_URL}/briefings?sort_by=generation_date&order=desc`);
            if (!response.ok) throw new Error(`HTTP error! status: ${response.status}`);
            allBriefings = await response.json(); // 获取数据并存入缓存
            renderBriefings(); // 首次渲染
        } catch (error) {
            console.error('获取简报失败:', error);
            showBriefingStatus('无法加载简报，请稍后重试。', 'error');
            if(briefingsList) briefingsList.innerHTML = '';
            if(latestBriefingSection) latestBriefingSection.innerHTML = '';
        }
    };

    const renderBriefings = () => {
        // 始终渲染“最新洞察”模块，确保页面结构稳定
        renderLatestBriefing();

        const sortBy = sortSelect.value;

        if (sortBy === 'importance_score') {
            // --- 重要性排序视图 ---
            // 将所有简报（包括最新的）都放入历史列表进行排序
            historicalBriefings = [...allBriefings]; 
            historicalBriefings.sort((a, b) => b.importance_score - a.importance_score);
        } else {
            // --- 最新发布排序视图 (默认) ---
            // 历史列表不包含最新一条，以避免与“最新洞察”模块重复
            historicalBriefings = allBriefings.slice(1);
        }

        currentPage = 0;
        
        if (historicalBriefings.length > 0) {
           renderHistoricalBriefing();
        } else {
           if(briefingsList) briefingsList.innerHTML = '';
           const statusMsg = sortBy === 'importance_score' ? '暂无任何简报。' : '暂无历史简报。';
           showBriefingStatus(statusMsg, 'success');
        }
    };

    const renderLatestBriefing = () => {
        if (!latestBriefingSection) return;
        latestBriefingSection.innerHTML = '';
        if (allBriefings.length === 0) {
            latestBriefingSection.style.display = 'none';
            return;
        }
        latestBriefingSection.style.display = 'block';

        const latestBriefing = allBriefings[0];
        const formattedDate = new Date(latestBriefing.generation_date).toLocaleString('zh-CN', { hour12: false });

        latestBriefingSection.innerHTML = `
            <div class="panel-header">
                <h2>最新洞察</h2>
                <span class="importance-badge">重要性: ${latestBriefing.importance_score}</span>
            </div>
            <div class="panel-content">
                <article class="briefing-card">
                    <p class="card-meta">发布于：${formattedDate}</p>
                    <div class="card-content">
                        <h4>时事简评</h4>
                        <p>${latestBriefing.briefing_summary.replace(/\n/g, '<br>')}</p>
                        <h4>未来关注点</h4>
                        <p>${latestBriefing.briefing_focus.replace(/\n/g, '<br>')}</p>
                    </div>
                </article>
            </div>
        `;
    };

    const renderHistoricalBriefing = () => {
        if (!briefingsList) return;
        briefingsList.innerHTML = '';
        if (historicalBriefings.length === 0) {
            showBriefingStatus('暂无历史简报。', 'success');
            if(paginationControls) paginationControls.style.display = 'none';
            return;
        }

        const briefing = historicalBriefings[currentPage];
        const card = document.createElement('article');
        card.className = 'briefing-card';
        const formattedDate = new Date(briefing.generation_date).toLocaleString('zh-CN', { hour12: false });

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
    
    const updatePaginationControls = () => {
        if (!paginationControls) return;
        if (historicalBriefings.length <= 1) {
            paginationControls.style.display = 'none';
            return;
        }
        
        paginationControls.style.display = 'flex';
        if(pageInfo) pageInfo.textContent = `第 ${currentPage + 1} / ${historicalBriefings.length} 篇`;
        if(prevButton) prevButton.disabled = currentPage === 0;
        if(nextButton) nextButton.disabled = currentPage === historicalBriefings.length - 1;
    };

    // --- Event Listeners ---
    if(themeSwitcher) themeSwitcher.addEventListener('click', toggleTheme);
    if(sortSelect) sortSelect.addEventListener('change', renderBriefings); // 当排序变化时，只重新渲染
    if(prevButton) prevButton.addEventListener('click', () => {
        if (currentPage > 0) {
            currentPage--;
            renderHistoricalBriefing();
        }
    });
    if(nextButton) nextButton.addEventListener('click', () => {
        if (currentPage < historicalBriefings.length - 1) {
            currentPage++;
            renderHistoricalBriefing();
        }
    });

    // --- Initial Load ---
    loadTheme();
    fetchAndRenderTrends();
    fetchAndCacheBriefings(); // 页面加载时，获取并缓存数据
});