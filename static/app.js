document.addEventListener('DOMContentLoaded', () => {
    // --- SHARED ELEMENTS & LOGIC ---
    const themeSwitcher = document.getElementById('theme-switcher');
    const API_BASE_URL = '/api/v1';
    let currentTheme = 'light';
    const CACHE_EXPIRATION_MS = 5 * 60 * 1000; // 5 minutes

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

    // Helper function to populate a single topic select dropdown
    function populateSingleSelect(selectElement, topics, includeEmptyOption = true) {
        const currentValue = selectElement.value; // Save current selected value
        selectElement.innerHTML = '';
        if (includeEmptyOption) {
            const emptyOption = document.createElement('option');
            emptyOption.value = '';
            emptyOption.textContent = selectElement.id.includes('primary') ? '请选择主要领域/主题' : '请选择次要领域/主题 (可选)';
            selectElement.appendChild(emptyOption);
        }

        topics.forEach(topic => {
            const option = document.createElement('option');
            option.value = topic.industry_name || topic; // Handle both object and string arrays
            option.textContent = topic.industry_name || topic;
            selectElement.appendChild(option);
        });

        // Restore selected value
        if (currentValue) {
            selectElement.value = currentValue;
        }
    }

    // Helper function to update secondary select options based on primary selection
    function updateSecondarySelectOptions(allTrends, primarySelect, secondarySelect) {
        const primaryValue = primarySelect.value;
        const filteredTrends = allTrends.filter(trend => trend.industry_name !== primaryValue);
        populateSingleSelect(secondarySelect, filteredTrends);
    }

    // --- PAGE-SPECIFIC INITIALIZATION ---
    // Determine which page is currently active and run its specific logic.
    if (document.getElementById('briefings-list')) {
        initializeMainPage();
    }
    else if (document.getElementById('trends-container') && document.getElementById('generate-report-section')) { // trends.html
        initializeTrendsPage();
    }
    else if (document.getElementById('trends-chart-section')) { // hot_trends.html
        initializeHotTrendsPage();
    }
    else if (document.getElementById('query-report-section')) { // report.html
        initializeReportPage();
    }

    // --- MAIN PAGE LOGIC (for index.html) ---
    function initializeMainPage() {
        const sortSelect = document.getElementById('sort-select');
        const briefingsList = document.getElementById('briefings-list');
        const loadStatus = document.getElementById('load-status');
        const latestBriefingSection = document.getElementById('latest-briefing-section');
        const paginationControls = document.getElementById('pagination-controls');
        const prevButton = document.getElementById('prev-button');
        const nextButton = document.getElementById('next-button');
        const pageInfo = document.getElementById('page-info');

        let allBriefings = [];
        let historicalBriefings = [];
        let currentPage = 0;
        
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
        // Initial load for main page
        fetchAndCacheBriefings();
    }

    // --- TRENDS PAGE LOGIC (for trends.html) ---
    function initializeTrendsPage() {
        const trendsContainer = document.getElementById('trends-container');
        const sortByScoreBtn = document.getElementById('sort-by-score');
        const sortByDateBtn = document.getElementById('sort-by-date');

        // Elements for report generation
        const generatePrimaryTopicSelect = document.getElementById('generate-primary-topic-select');
        const generateSecondaryTopicSelect = document.getElementById('generate-secondary-topic-select');
        const generateReportBtn = document.getElementById('generate-report-btn');
        const generateTopicPreview = document.getElementById('generate-topic-preview');
        const generateReportStatus = document.getElementById('generate-report-status');

        let allTrendsForTrendsPage = []; // To store all trends for this page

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
                    console.log(`Cache hit for ${sortBy}. Rendering from sessionStorage.`);
                    renderAllTrends(data);
                    // Populate topic selects for report generation
                    allTrendsForTrendsPage = data; // Ensure allTrendsForTrendsPage is updated from cache
                    populateSingleSelect(generatePrimaryTopicSelect, data);
                    updateSecondarySelectOptions(allTrendsForTrendsPage, generatePrimaryTopicSelect, generateSecondaryTopicSelect);
                    return; // Skip fetch
                }
            }

            trendsContainer.innerHTML = '<div class="loading-placeholder">正在加载热点数据...</div>';
            console.log(`Fetching trends with sortBy=${sortBy}`);
            try {
                const response = await fetch(`${API_BASE_URL}/trends?sort_by=${sortBy}&limit=50`);
                console.log('Trends API response status:', response.status);
                if (!response.ok) throw new Error(`HTTP error! status: ${response.status}`);
                const trends = await response.json();
                console.log('Fetched trends data:', trends);
                
                // Save to cache
                const itemToCache = {
                    data: trends,
                    timestamp: Date.now()
                };
                sessionStorage.setItem(cacheKey, JSON.stringify(itemToCache));
                
                renderAllTrends(trends);
                // Populate topic selects for report generation
                allTrendsForTrendsPage = trends; // Store all trends
                populateSingleSelect(generatePrimaryTopicSelect, trends);
                updateSecondarySelectOptions(allTrendsForTrendsPage, generatePrimaryTopicSelect, generateSecondaryTopicSelect);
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

        // Update report topic preview
        const updateGenerateTopicPreview = () => {
            const primary = generatePrimaryTopicSelect.value;
            const secondary = generateSecondaryTopicSelect.value;
            let previewText = '';
            let isValid = true;

            if (!primary) {
                previewText = '请选择一个主要领域/主题。';
                isValid = false;
            } else if (primary && secondary && primary === secondary) {
                previewText = '主要领域和次要领域不能相同。';
                isValid = false;
            } else if (primary) {
                if (secondary) {
                    previewText = `${primary} 视角下的 ${secondary} 深度报告`;
                } else {
                    previewText = `${primary} 趋势分析报告`;
                }
            }
            generateTopicPreview.textContent = previewText;
            generateReportBtn.disabled = !isValid; // Disable button if invalid
            generateReportStatus.textContent = ''; // Clear status on change
        };

        if (generatePrimaryTopicSelect) {
            generatePrimaryTopicSelect.addEventListener('change', () => {
                updateSecondarySelectOptions(allTrendsForTrendsPage, generatePrimaryTopicSelect, generateSecondaryTopicSelect);
                updateGenerateTopicPreview();
            });
        }
        if (generateSecondaryTopicSelect) generateSecondaryTopicSelect.addEventListener('change', updateGenerateTopicPreview);

        // Generate report button click handler
        if (generateReportBtn) {
            generateReportBtn.addEventListener('click', async () => {
                const primaryTopic = generatePrimaryTopicSelect.value;
                const secondaryTopic = generateSecondaryTopicSelect.value;

                if (!primaryTopic) {
                    generateReportStatus.textContent = '请选择一个主要领域/主题。';
                    generateReportStatus.style.color = 'red';
                    return;
                }

                generateReportStatus.textContent = '正在生成报告，请稍候...';
                generateReportStatus.style.color = 'var(--text-color-secondary)';
                generateReportBtn.disabled = true;

                try {
                    const response = await fetch(`${API_BASE_URL}/reports`, {
                        method: 'POST',
                        headers: {
                            'Content-Type': 'application/json',
                        },
                        body: JSON.stringify({
                            topic: generateTopicPreview.textContent,
                        }),
                    });

                    if (!response.ok) {
                        const errorData = await response.json();
                        throw new Error(errorData.detail || `HTTP error! status: ${response.status}`);
                    }

                    const result = await response.json();
                    generateReportStatus.textContent = `正在生成报告:${generateTopicPreview.textContent},请在稍后于报告中心页面查看`;
                    generateReportStatus.style.color = 'green';
                    // Optionally, redirect to report.html or show a link
                    // window.location.href = `report.html?title=${encodeURIComponent(result.report_title)}`;
                } catch (error) {
                    console.error('生成报告失败:', error);
                    generateReportStatus.textContent = `生成报告失败: ${error.message}`;
                    generateReportStatus.style.color = 'red';
                } finally {
                    generateReportBtn.disabled = false;
                }
            });
        }

        // Initial load for the trends page
        fetchAndRenderAllTrends('score');
    }

    // --- HOT TRENDS PAGE LOGIC (for hot_trends.html) ---
    function initializeHotTrendsPage() {
        const trendsChartContainer = document.getElementById('trends-chart-container');
        let trendsChart = null;
        const TRENDS_DEFAULT_LIMIT = 10;

        // New function to fetch and render high importance news
        const fetchAndRenderHighImportanceNews = async () => {
            const newsList = document.getElementById('high-importance-news-list');
            if (!newsList) return;

            newsList.innerHTML = '<div class="loading-placeholder">正在加载高重要性新闻...</div>';

            try {
                const response = await fetch(`${API_BASE_URL}/high_importance_news`);
                if (!response.ok) throw new Error(`HTTP error! status: ${response.status}`);
                const news = await response.json();

                newsList.innerHTML = ''; // Clear loading placeholder

                if (news.length === 0) {
                    newsList.innerHTML = '<p class="status-message">暂无高重要性新闻。</p>';
                    return;
                }

                news.forEach(item => {
                    const listItem = document.createElement('li');
                    listItem.className = 'news-item';
                    const formattedDate = new Date(item.published_time).toLocaleString('zh-CN', {
                        year: 'numeric', month: 'numeric', day: 'numeric',
                        hour: '2-digit', minute: '2-digit', hour12: false
                    });

                    listItem.innerHTML = `
                        <a href="${item.link}" target="_blank" rel="noopener noreferrer" class="news-title">${item.title} <span class="news-time">${formattedDate}</span></a>
                        <p class="news-summary">${item.summary}</p>
                    `;
                    newsList.appendChild(listItem);
                });

            } catch (error) {
                console.error('获取高重要性新闻失败:', error);
                newsList.innerHTML = '<p class="status-message error">无法加载高重要性新闻。</p>';
            }
        };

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
                tooltip: {
                    trigger: 'axis',
                    axisPointer: { type: 'shadow' },
                    formatter: '{b}: <strong style="color: #e94560;">{c}</strong>' // 自定义Tooltip
                },
                grid: { left: '3%', right: '8%', bottom: '3%', containLabel: true }, // 给右侧留出数值空间
                xAxis: { type: 'value', boundaryGap: [0, 0.01], splitLine: { show: false } }, // 隐藏X轴分割线
                yAxis: {
                    type: 'category',
                    data: trends.map(t => t.industry_name).reverse(),
                    axisLabel: {
                        fontSize: 14,
                        fontWeight: '500', // 从 bold 改为 500
                        color: 'var(--text-color)' // 使用CSS变量
                    },
                    axisLine: { show: false }, // 隐藏Y轴线
                    axisTick: { show: false } // 隐藏Y轴刻度
                },
                series: [{
                    name: '热度分数',
                    type: 'bar',
                    data: trends.map(t => t.score).reverse(),
                    itemStyle: {
                        borderRadius: [0, 5, 5, 0],
                        color: new echarts.graphic.LinearGradient(1, 0, 0, 0, [
                            { offset: 0, color: 'rgba(52, 152, 219, 0.7)' }, // 渐变色调透明一些
                            { offset: 1, color: 'rgba(52, 152, 219, 1)' }
                        ])
                    },
                    emphasis: { itemStyle: { color: '#e94560' } },
                    label: { // 新增：直接在图上显示数值
                        show: true,
                        position: 'right',
                        fontWeight: 'bold',
                        color: 'var(--primary-color)',
                        formatter: '{c}'
                    }
                }],
                animationEasing: 'cubicInOut', // 新增：动画效果
                animationDuration: 1000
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
                console.log('Fetching top 10 trends...');
                const response = await fetch(`${API_BASE_URL}/trends?sort_by=score&limit=${TRENDS_DEFAULT_LIMIT}`);
                console.log('Top 10 Trends API response status:', response.status);
                if (!response.ok) throw new Error(`HTTP error! status: ${response.status}`);
                const trends = await response.json();
                console.log('Fetched top 10 trends data:', trends);
                
                const itemToCache = { data: trends, timestamp: Date.now() };
                sessionStorage.setItem(cacheKey, JSON.stringify(itemToCache));

                renderTrendsChart(trends);
            } catch (error) {
                console.error('获取趋势数据失败:', error);
                if(trendsChartContainer) trendsChartContainer.innerHTML = '<p class="status-message error">无法加载热点趋势图表。</p>';
            }
        };

        // Initial load for hot trends page
        fetchAndRenderTrends();
        fetchAndRenderHighImportanceNews(); // Call the new function here
    }

    // --- REPORT PAGE LOGIC (for report.html) ---
    function initializeReportPage() {
        const queryPrimaryTopicSelect = document.getElementById('query-primary-topic-select');
        const querySecondaryTopicSelect = document.getElementById('query-secondary-topic-select');
        const queryByTopicBtn = document.getElementById('query-by-topic-btn');
        const queryTopicPreview = document.getElementById('query-topic-preview');
        const queriedReportContainer = document.getElementById('queried-report-container');
        const latestReportContainer = document.getElementById('latest-report-container');

        let allTrendsForReportPage = []; // To store all trends for this page

        // Function to fetch and populate report topics (using trends data)
        const fetchAndPopulateReportTopicsFromTrends = async () => {
            try {
                const response = await fetch(`${API_BASE_URL}/trends?limit=50`); // Fetch trends data
                if (!response.ok) throw new Error(`HTTP error! status: ${response.status}`);
                const trends = await response.json();

                allTrendsForReportPage = trends; // Store all trends
                populateSingleSelect(queryPrimaryTopicSelect, trends);
                updateSecondarySelectOptions(allTrendsForReportPage, queryPrimaryTopicSelect, querySecondaryTopicSelect);

            } catch (error) {
                console.error('获取报告主题失败:', error);
                // Handle error, e.g., display a message to the user
            }
        };

        // Update query topic preview
        const updateQueryTopicPreview = () => {
            const primary = queryPrimaryTopicSelect.value;
            const secondary = querySecondaryTopicSelect.value;
            let previewText = '';
            let isValid = true;

            if (!primary) {
                previewText = '请选择一个主要领域/主题。';
                isValid = false;
            } else if (primary && secondary && primary === secondary) {
                previewText = '主要领域和次要领域不能相同。';
                isValid = false;
            } else if (primary) {
                if (secondary) {
                    previewText = `${primary} 视角下的 ${secondary} 深度报告`;
                } else {
                    previewText = `${primary} 趋势分析报告`;
                }
            }
            queryTopicPreview.textContent = previewText;
            queryByTopicBtn.disabled = !isValid; // Disable button if invalid
            queriedReportContainer.innerHTML = ''; // Clear previous query result
            queriedReportContainer.style.display = 'none';
        };

        if (queryPrimaryTopicSelect) {
            queryPrimaryTopicSelect.addEventListener('change', () => {
                updateSecondarySelectOptions(allTrendsForReportPage, queryPrimaryTopicSelect, querySecondaryTopicSelect);
                updateQueryTopicPreview();
            });
        }
        if (querySecondaryTopicSelect) querySecondaryTopicSelect.addEventListener('change', updateQueryTopicPreview);

        // Query report by topic button click handler
        if (queryByTopicBtn) {
            queryByTopicBtn.addEventListener('click', async () => {
                const primaryTopic = queryPrimaryTopicSelect.value;
                const secondaryTopic = querySecondaryTopicSelect.value;

                if (!primaryTopic) {
                    queriedReportContainer.innerHTML = '<p class="status-message error">请选择一个主要领域/主题进行查询。</p>';
                    queriedReportContainer.style.display = 'block';
                    return;
                }

                queriedReportContainer.innerHTML = '<div class="loading-placeholder">正在查询报告...</div>';
                queriedReportContainer.style.display = 'block';

                try {
                    const fullTopic = queryTopicPreview.textContent; // Get the full generated topic
                    const response = await fetch(`${API_BASE_URL}/reports/search`, {
                        method: 'POST',
                        headers: {
                            'Content-Type': 'application/json',
                        },
                        body: JSON.stringify({ topic: fullTopic }),
                    });

                    if (!response.ok) {
                        const errorData = await response.json();
                        throw new Error(errorData.detail || `HTTP error! status: ${response.status}`);
                    }
                    const report = await response.json();

                    if (report && report.report_content) {
                        queriedReportContainer.innerHTML = `
                            <div class="panel-header">
                                <h2>${report.topic}</h2>
                            </div>
                            <div class="panel-content">
                                ${marked.parse(report.report_content)}
                            </div>
                        `;
                    } else {
                        queriedReportContainer.innerHTML = '<p class="status-message">未找到匹配的报告。</p>';
                    }
                } catch (error) {
                    console.error('查询报告失败:', error);
                    queriedReportContainer.innerHTML = `<p class="status-message error">查询报告失败: ${error.message}</p>`;
                }
            });
        }

        // Fetch and display the latest report
        const fetchLatestReport = async () => {
            if (!latestReportContainer) return;
            latestReportContainer.innerHTML = '<div class="loading-placeholder">正在加载最新报告...</div>';

            try {
                const response = await fetch(`${API_BASE_URL}/reports/latest`);
                if (!response.ok) {
                    const errorData = await response.json();
                    throw new Error(errorData.detail || `HTTP error! status: ${response.status}`);
                }
                const report = await response.json();

                if (report && report.report_content) {
                    latestReportContainer.innerHTML = `
                        <div class="panel-header">
                            <h2>${report.topic}</h2>
                        </div>
                        <div class="panel-content">
                            ${marked.parse(report.report_content)}
                        </div>
                    `;
                } else {
                    latestReportContainer.innerHTML = '<p class="status-message">暂无最新报告。</p>';
                }
            } catch (error) {
                console.error('加载最新报告失败:', error);
                latestReportContainer.innerHTML = `<p class="status-message error">加载最新报告失败: ${error.message}</p>`;
            }
        };

        // Initial calls for report page
        fetchAndPopulateReportTopicsFromTrends();
        fetchLatestReport();
    }
});