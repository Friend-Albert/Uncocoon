document.addEventListener('DOMContentLoaded', () => {
    // --- SHARED ELEMENTS & LOGIC ---
    const themeSwitcher = document.getElementById('theme-switcher');
    const API_BASE_URL = '/api/v1';
    let currentTheme = 'light';

    // --- THEME MANAGEMENT ---
    const applyTheme = (theme) => {
        document.body.classList.remove('light-theme', 'dark-theme');
        document.body.classList.add(`${theme}-theme`);
        currentTheme = theme;
        localStorage.setItem('theme', theme);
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

    // Initial load for theme (applies to all pages)
    loadTheme();
    if (themeSwitcher) {
        themeSwitcher.addEventListener('click', toggleTheme);
    }

    // --- PAGE-SPECIFIC INITIALIZATION ---
    // Determine which page is currently active and run its specific logic.
    if (document.getElementById('briefings-list')) {
        initializeMainPage();
    } else if (document.getElementById('trends-container')) {
        initializeTrendsPage();
    }

    // --- MAIN PAGE LOGIC (for index.html) ---
    function initializeMainPage() {
        const sortSelect = document.getElementById('sort-select');
        const briefingsList = document.getElementById('briefings-list');
        const loadStatus = document.getElementById('load-status');
        const latestBriefingSection = document.getElementById('latest-briefing-section');
        const trendsChartContainer = document.getElementById('trends-chart-container');
        const paginationControls = document.getElementById('pagination-controls');
        const prevButton = document.getElementById('prev-button');
        const nextButton = document.getElementById('next-button');
        const pageInfo = document.getElementById('page-info');

        let allBriefings = [];
        let historicalBriefings = [];
        let currentPage = 0;
        let trendsChart = null;
        const TRENDS_DEFAULT_LIMIT = 10;
        const CACHE_EXPIRATION_MS = 5 * 60 * 1000; // 5 minutes

        const renderTrendsChart = (trends) => {
            if (!trendsChartContainer) return;
            if (!trends || trends.length === 0) {
                trendsChartContainer.innerHTML = '<p class="status-message">暂无热点趋势数据。</p>';
                return;
            }
            if (trendsChart) trendsChart.dispose();
            
            trendsChart = echarts.init(trendsChartContainer, currentTheme === 'dark' ? 'dark' : null);

            const chartOption = {
                backgroundColor: 'transparent',
                tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' } },
                grid: { left: '3%', right: '4%', bottom: '3%', containLabel: true },
                xAxis: { type: 'value', boundaryGap: [0, 0.01] },
                yAxis: {
                    type: 'category',
                    data: trends.map(t => t.industry_name).reverse(),
                    axisLabel: { fontSize: 14, fontWeight: 'bold' }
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
                    emphasis: { itemStyle: { color: '#e94560' } }
                }]
            };
            trendsChart.setOption(chartOption);
            window.addEventListener('resize', () => trendsChart.resize());
        };

        const fetchAndRenderTrends = async () => {
            const cacheKey = 'trendsData-top10';
            const cachedItem = sessionStorage.getItem(cacheKey);

            if (cachedItem) {
                const { data, timestamp } = JSON.parse(cachedItem);
                if (Date.now() - timestamp < CACHE_EXPIRATION_MS) {
                    renderTrendsChart(data);
                    return;
                }
            }

            try {
                const response = await fetch(`${API_BASE_URL}/trends?sort_by=score&limit=${TRENDS_DEFAULT_LIMIT}`);
                if (!response.ok) throw new Error(`HTTP error! status: ${response.status}`);
                const trends = await response.json();
                
                const itemToCache = { data: trends, timestamp: Date.now() };
                sessionStorage.setItem(cacheKey, JSON.stringify(itemToCache));

                renderTrendsChart(trends);
            } catch (error) {
                console.error('获取趋势数据失败:', error);
                if(trendsChartContainer) trendsChartContainer.innerHTML = '<p class="status-message error">无法加载热点趋势图表。</p>';
            }
        };
        
        const showBriefingStatus = (message, type) => {
            if (!loadStatus) return;
            loadStatus.textContent = message;
            loadStatus.className = `status-message ${type}`;
            loadStatus.style.display = message ? 'block' : 'none';
        };

        const fetchAndCacheBriefings = async () => {
            const cacheKey = 'briefingsData';
            const cachedItem = sessionStorage.getItem(cacheKey);

            if (cachedItem) {
                const { data, timestamp } = JSON.parse(cachedItem);
                if (Date.now() - timestamp < CACHE_EXPIRATION_MS) {
                    allBriefings = data;
                    renderBriefings();
                    return;
                }
            }

            if(briefingsList) briefingsList.innerHTML = '<div class="skeleton-loader"></div>';
            if(latestBriefingSection) latestBriefingSection.innerHTML = '<div class="skeleton-loader"></div>';
            showBriefingStatus('', '');
            if(paginationControls) paginationControls.style.display = 'none';

            try {
                const response = await fetch(`${API_BASE_URL}/briefings?sort_by=generation_date&order=desc`);
                if (!response.ok) throw new Error(`HTTP error! status: ${response.status}`);
                const briefings = await response.json();
                
                const itemToCache = { data: briefings, timestamp: Date.now() };
                sessionStorage.setItem(cacheKey, JSON.stringify(itemToCache));

                allBriefings = briefings;
                renderBriefings();
            } catch (error) {
                console.error('获取简报失败:', error);
                showBriefingStatus('无法加载简报，请稍后重试。', 'error');
                if(briefingsList) briefingsList.innerHTML = '';
                if(latestBriefingSection) latestBriefingSection.innerHTML = '';
            }
        };

        const renderBriefings = () => {
            renderLatestBriefing();
            const sortBy = sortSelect.value;

            if (sortBy === 'importance_score') {
                historicalBriefings = [...allBriefings]; 
                historicalBriefings.sort((a, b) => b.importance_score - a.importance_score);
            } else {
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

        if(sortSelect) sortSelect.addEventListener('change', renderBriefings);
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

        // Initial load for main page
        fetchAndRenderTrends();
        fetchAndCacheBriefings();
    }

    // --- TRENDS PAGE LOGIC (for trends.html) ---
    function initializeTrendsPage() {
        const trendsContainer = document.getElementById('trends-container');
        const sortByScoreBtn = document.getElementById('sort-by-score');
        const sortByDateBtn = document.getElementById('sort-by-date');
        const CACHE_EXPIRATION_MS = 5 * 60 * 1000; // 5 minutes

        const renderAllTrends = (trends) => {
            trendsContainer.innerHTML = ''; // Clear loading placeholder

            if (!trends || trends.length === 0) {
                trendsContainer.innerHTML = '<p class="status-message">暂无热点趋势数据。</p>';
                return;
            }

            trends.forEach(trend => {
                const trendCard = document.createElement('div');
                trendCard.className = 'trend-card';

                const scoreFormatted = trend.score.toFixed(2);
                const dateFormatted = new Date(trend.last_updated).toLocaleString('zh-CN', {
                    year: 'numeric', month: 'long', day: 'numeric',
                    hour: '2-digit', minute: '2-digit'
                });

                trendCard.innerHTML = `
                    <div class="trend-card-info">
                        <h3 class="trend-card-name">${trend.industry_name}</h3>
                        <p class="trend-card-meta">最后更新: ${dateFormatted}</p>
                    </div>
                    <div class="trend-card-score">
                        <span class="score-value">${scoreFormatted}</span>
                        <span class="score-label">热度</span>
                    </div>
                `;
                trendsContainer.appendChild(trendCard);
            });
        };

        const fetchAndRenderAllTrends = async (sortBy = 'score') => {
            const cacheKey = `trendsData-${sortBy}`;
            const cachedItem = sessionStorage.getItem(cacheKey);

            if (cachedItem) {
                const { data, timestamp } = JSON.parse(cachedItem);
                if (Date.now() - timestamp < CACHE_EXPIRATION_MS) {
                    // console.log(`Cache hit for ${sortBy}. Rendering from sessionStorage.`);
                    renderAllTrends(data);
                    return; // Skip fetch
                }
            }

            trendsContainer.innerHTML = '<div class="loading-placeholder">正在加载热点数据...</div>';
            try {
                const response = await fetch(`${API_BASE_URL}/trends?sort_by=${sortBy}&limit=50`);
                if (!response.ok) throw new Error(`HTTP error! status: ${response.status}`);
                const trends = await response.json();
                
                // Save to cache
                const itemToCache = {
                    data: trends,
                    timestamp: Date.now()
                };
                sessionStorage.setItem(cacheKey, JSON.stringify(itemToCache));
                
                renderAllTrends(trends);
            } catch (error) {
                console.error(`获取全部趋势数据失败 (sortBy=${sortBy}):`, error);
                trendsContainer.innerHTML = '<p class="status-message error">无法加载热点趋势数据。</p>';
            }
        };

        sortByScoreBtn.addEventListener('click', () => {
            sortByScoreBtn.classList.add('active');
            sortByDateBtn.classList.remove('active');
            fetchAndRenderAllTrends('score');
        });

        sortByDateBtn.addEventListener('click', () => {
            sortByDateBtn.classList.add('active');
            sortByScoreBtn.classList.remove('active');
            fetchAndRenderAllTrends('last_updated');
        });

        // Initial load for the trends page
        fetchAndRenderAllTrends('score');
    }
});