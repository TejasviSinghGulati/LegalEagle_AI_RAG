/**
 * Frontend JS for LegalEagle AI
 * Handles user interactions and API calls
 */

// Backend URL 
const API_BASE_URL = 'http://127.0.0.1:5000';

// Grab all the DOM elements we need
const elements = {
    queryInput: document.getElementById('queryInput'),
    searchBtn: document.getElementById('searchBtn'),
    useReranking: document.getElementById('useReranking'),
    searchType: document.getElementById('searchType'),
    resultsSection: document.getElementById('resultsSection'),
    loadingState: document.getElementById('loadingState'),
    answerContainer: document.getElementById('answerContainer'),
    answerContent: document.getElementById('answerContent'),
    sourcesContainer: document.getElementById('sourcesContainer'),
    errorState: document.getElementById('errorState'),
    errorMessage: document.getElementById('errorMessage'),
    searchMethod: document.getElementById('searchMethod'),
    quickSearchResults: document.getElementById('quickSearchResults'),
    quickSearchContainer: document.getElementById('quickSearchContainer'),
    totalSections: document.getElementById('totalSections'),
    totalChunks: document.getElementById('totalChunks'),
    systemStatus: document.getElementById('systemStatus'),
    sectionModal: document.getElementById('sectionModal'),
    modalTitle: document.getElementById('modalTitle'),
    modalBody: document.getElementById('modalBody'),
    modalClose: document.getElementById('modalClose')
};

// App state
let currentQuery = '';
let isSearching = false;
let connectionRetries = 0;
const maxRetries = 3;

// Start everything up when page loads
document.addEventListener('DOMContentLoaded', async () => {
    console.log('Starting LegalEagle AI...');
    await initApp();
});

// Initialize the app
async function initApp() {
    try {
        await checkHealth();
        await loadStats();
        setupEvents();
        
        // Focus on search box
        elements.queryInput.focus();
        console.log('App ready!');
    } catch (error) {
        console.error('Startup failed:', error);
        showError('Could not connect to backend. Make sure the server is running on port 5000.');
    }
}

// Set up all event listeners
function setupEvents() {
    // Search button
    elements.searchBtn.addEventListener('click', handleSearch);
    
    // Enter key in search
    elements.queryInput.addEventListener('keypress', (e) => {
        if (e.key === 'Enter') {
            handleSearch();
        }
    });
    
    // Search suggestions with debounce
    let searchTimeout;
    elements.queryInput.addEventListener('input', (e) => {
        clearTimeout(searchTimeout);
        const query = e.target.value.trim();
        
        if (query.length > 2) {
            searchTimeout = setTimeout(() => {
                doQuickSearch(query);
            }, 500);
        } else {
            hideQuickSearch();
        }
    });
    
    // Example query buttons
    document.querySelectorAll('.example-btn').forEach(btn => {
        btn.addEventListener('click', (e) => {
            const query = e.target.dataset.query;
            elements.queryInput.value = query;
            handleSearch();
        });
    });
    
    // Modal close
    if (elements.modalClose) {
        elements.modalClose.addEventListener('click', closeModal);
    }
    
    if (elements.sectionModal) {
        elements.sectionModal.addEventListener('click', (e) => {
            if (e.target === elements.sectionModal) {
                closeModal();
            }
        });
    }
}

// API call wrapper with retry logic
async function callAPI(endpoint, options = {}) {
    const url = `${API_BASE_URL}${endpoint}`;
    const config = {
        timeout: 30000,
        ...options,
        headers: {
            'Content-Type': 'application/json',
            'Accept': 'application/json',
            ...options.headers
        }
    };
    
    console.log(`API call: ${url}`);
    
    try {
        const controller = new AbortController();
        const timeoutId = setTimeout(() => controller.abort(), config.timeout);
        
        const response = await fetch(url, {
            ...config,
            signal: controller.signal
        });
        
        clearTimeout(timeoutId);
        
        if (!response.ok) {
            throw new Error(`HTTP ${response.status}: ${response.statusText}`);
        }
        
        const data = await response.json();
        console.log('API success:', endpoint);
        connectionRetries = 0;
        return data;
        
    } catch (error) {
        console.error(`API failed for ${endpoint}:`, error);
        
        if (error.name === 'AbortError') {
            throw new Error('Request timed out');
        } else if (error.message.includes('Failed to fetch')) {
            connectionRetries++;
            if (connectionRetries < maxRetries) {
                console.log(`Retrying... (${connectionRetries}/${maxRetries})`);
                await new Promise(resolve => setTimeout(resolve, 2000));
                return callAPI(endpoint, options);
            } else {
                throw new Error('Cannot connect to server. Is the backend running on port 5000?');
            }
        }
        throw error;
    }
}

// Check if backend is alive
async function checkHealth() {
    try {
        const data = await callAPI('/health');
        
        if (data.status === 'healthy') {
            updateStatus('Online', true);
        } else {
            updateStatus('Loading', false);
        }
    } catch (error) {
        console.error('Health check failed:', error);
        updateStatus('Offline', false);
        throw error;
    }
}

// Update the status indicator
function updateStatus(status, isOnline) {
    const statusElement = elements.systemStatus;
    if (!statusElement) return;
    
    const statusDot = statusElement.querySelector('.status-dot');
    const statusText = statusElement.querySelector('span:last-child');
    
    if (statusText) statusText.textContent = status;
    
    if (statusDot) {
        if (isOnline) {
            statusDot.classList.add('active');
            statusElement.style.color = 'var(--success-color)';
        } else {
            statusDot.classList.remove('active');
            statusElement.style.color = 'var(--error-color)';
        }
    }
}

// Load system stats
async function loadStats() {
    try {
        const data = await callAPI('/api/stats');
        
        if (data.success) {
            if (elements.totalSections) {
                elements.totalSections.textContent = data.stats.total_sections || '0';
            }
            if (elements.totalChunks) {
                elements.totalChunks.textContent = data.stats.total_chunks || '0';
            }
        }
    } catch (error) {
        console.error('Failed to load stats:', error);
        if (elements.totalSections) elements.totalSections.textContent = '-';
        if (elements.totalChunks) elements.totalChunks.textContent = '-';
    }
}

// Main search function
async function handleSearch() {
    const query = elements.queryInput.value.trim();
    
    if (!query) {
        showError('Please enter a question');
        return;
    }
    
    if (isSearching) {
        return;
    }
    
    currentQuery = query;
    isSearching = true;
    
    // Update UI
    elements.searchBtn.disabled = true;
    elements.searchBtn.textContent = 'Searching...';
    
    hideQuickSearch();
    showLoading();
    
    try {
        const useReranking = elements.useReranking ? elements.useReranking.checked : true;
        
        const data = await callAPI('/api/query', {
            method: 'POST',
            body: JSON.stringify({
                question: query,
                use_reranking: useReranking
            })
        });
        
        if (data.success) {
            showResults(data.data);
        } else {
            showError(data.error || 'Query failed');
        }
        
    } catch (error) {
        console.error('Search error:', error);
        showError(error.message || 'Could not connect to server');
    } finally {
        isSearching = false;
        elements.searchBtn.disabled = false;
        elements.searchBtn.innerHTML = `
            <svg width="20" height="20" viewBox="0 0 20 20" fill="none">
                <circle cx="9" cy="9" r="7" stroke="currentColor" stroke-width="2"/>
                <path d="M14 14L18 18" stroke="currentColor" stroke-width="2" stroke-linecap="round"/>
            </svg>
            Search
        `;
        hideLoading();
    }
}

// Quick search for suggestions
async function doQuickSearch(query) {
    try {
        const searchType = elements.searchType ? elements.searchType.value : 'hybrid';
        const data = await callAPI('/api/search', {
            method: 'POST',
            body: JSON.stringify({
                query: query,
                search_type: searchType,
                limit: 3
            })
        });
        
        if (data.success && data.results.length > 0) {
            showQuickSearchResults(data.results);
        } else {
            hideQuickSearch();
        }
    } catch (error) {
        console.error('Quick search error:', error);
        hideQuickSearch();
    }
}

// Display the main search results
function showResults(data) {
    // Show search method used
    if (elements.searchMethod) {
        elements.searchMethod.textContent = data.search_method || 'hybrid';
    }
    
    // Format and show answer
    const formattedAnswer = formatAnswer(data.answer);
    if (elements.answerContent) {
        elements.answerContent.innerHTML = formattedAnswer;
    }
    
    // Show sources
    showSources(data.sources);
    
    // Make results visible
    if (elements.resultsSection) elements.resultsSection.classList.remove('hidden');
    if (elements.answerContainer) elements.answerContainer.classList.remove('hidden');
    if (elements.errorState) elements.errorState.classList.add('hidden');
    
    // Scroll to results
    if (elements.resultsSection) {
        elements.resultsSection.scrollIntoView({ behavior: 'smooth', block: 'start' });
    }
}

// Format the answer with better citations
function formatAnswer(answer) {
    if (!answer) return 'No answer available';
    
    // Highlight section references
    let formatted = answer.replace(/\[Section (\d+[A-Z]?)\]/g,
        '<strong class="section-ref" data-section="$1">[Section $1]</strong>');
    
    // Handle multiple section refs
    formatted = formatted.replace(/\[Section (\d+[A-Z]?), (\d+[A-Z]?), (\d+[A-Z]?)\]/g,
        '<strong class="section-ref">[Section $1, $2, $3]</strong>');
    
    // Convert newlines to paragraphs
    const paragraphs = formatted.split('\n\n');
    formatted = paragraphs.map(p => p.trim() ? `<p>${p}</p>` : '').join('');
    
    return formatted;
}

// Show the source sections
function showSources(sources) {
    if (!elements.sourcesContainer) return;
    
    elements.sourcesContainer.innerHTML = '';
    
    if (!sources || sources.length === 0) {
        elements.sourcesContainer.innerHTML = '<p class="no-sources">No sources found</p>';
        return;
    }
    
    sources.forEach(source => {
        const sourceCard = createSourceCard(source);
        elements.sourcesContainer.appendChild(sourceCard);
    });
}

// Create a source card element
function createSourceCard(source) {
    const card = document.createElement('div');
    card.className = 'source-card';
    card.onclick = () => getSectionDetails(source.section);
    
    const relevancePercent = Math.round((source.relevance_score || 0) * 100);
    const relevanceClass = (source.relevance_score || 0) > 0.7 ? 'high' :
                          (source.relevance_score || 0) > 0.4 ? 'medium' : 'low';
    
    card.innerHTML = `
        <div class="source-section">Section ${source.section || 'Unknown'}</div>
        <div class="source-title">${source.title || 'No title available'}</div>
        <div class="source-score relevance-${relevanceClass}">
            Relevance: ${relevancePercent}%
        </div>
    `;
    
    return card;
}

// Show quick search suggestions
function showQuickSearchResults(results) {
    if (!elements.quickSearchContainer) return;
    
    elements.quickSearchContainer.innerHTML = '';
    
    results.forEach(result => {
        const item = document.createElement('div');
        item.className = 'quick-search-item';
        item.innerHTML = `
            <strong>Section ${result.section_number || 'Unknown'}</strong> - ${result.section_title || 'No title'}
            <p class="excerpt">${result.excerpt || 'No excerpt available'}</p>
        `;
        item.onclick = () => {
            elements.queryInput.value = `Tell me about Section ${result.section_number}`;
            handleSearch();
        };
        
        elements.quickSearchContainer.appendChild(item);
    });
    
    if (elements.quickSearchResults) {
        elements.quickSearchResults.classList.remove('hidden');
    }
}

// Hide quick search
function hideQuickSearch() {
    if (elements.quickSearchResults) {
        elements.quickSearchResults.classList.add('hidden');
    }
}

// Get details for a specific section
async function getSectionDetails(sectionNumber) {
    if (!sectionNumber) return;
    
    try {
        const data = await callAPI(`/api/section/${sectionNumber}`);
        
        if (data.success) {
            showSectionModal(data.section);
        } else {
            showError(`Could not get details for Section ${sectionNumber}`);
        }
    } catch (error) {
        console.error('Error getting section:', error);
        showError('Failed to get section details');
    }
}

// Show section details in modal
function showSectionModal(section) {
    if (!elements.modalTitle || !elements.modalBody || !elements.sectionModal) return;
    
    elements.modalTitle.textContent = `Section ${section.section_number} - ${section.section_title}`;
    
    elements.modalBody.innerHTML = `
        <div class="section-details">
            <p><strong>Chapter:</strong> ${section.chapter} - ${section.chapter_title}</p>
            <div class="section-content">
                <h4>Full Text:</h4>
                <p>${section.content}</p>
            </div>
            ${section.keywords && section.keywords.length > 0 ? `
                <div class="section-keywords">
                    <h4>Keywords:</h4>
                    <div class="keywords">
                        ${Array.isArray(section.keywords) ?
                            section.keywords.map(k => `<span class="keyword">${k}</span>`).join('') :
                            section.keywords.split(',').map(k => `<span class="keyword">${k.trim()}</span>`).join('')
                        }
                    </div>
                </div>
            ` : ''}
            ${section.cross_references && section.cross_references.length > 0 ? `
                <div class="section-references">
                    <h4>Cross References:</h4>
                    <div class="references">
                        ${Array.isArray(section.cross_references) ?
                            section.cross_references.map(r => `<span class="reference">Section ${r}</span>`).join('') :
                            section.cross_references.split(',').map(r => `<span class="reference">Section ${r.trim()}</span>`).join('')
                        }
                    </div>
                </div>
            ` : ''}
        </div>
    `;
    
    elements.sectionModal.classList.remove('hidden');
}

// Close modal
function closeModal() {
    if (elements.sectionModal) {
        elements.sectionModal.classList.add('hidden');
    }
}

// Show loading state
function showLoading() {
    if (elements.resultsSection) elements.resultsSection.classList.remove('hidden');
    if (elements.loadingState) elements.loadingState.classList.remove('hidden');
    if (elements.answerContainer) elements.answerContainer.classList.add('hidden');
    if (elements.errorState) elements.errorState.classList.add('hidden');
}

// Hide loading state
function hideLoading() {
    if (elements.loadingState) elements.loadingState.classList.add('hidden');
}

// Show error message
function showError(message) {
    console.error('Error:', message);
    
    if (elements.errorMessage) elements.errorMessage.textContent = message;
    if (elements.resultsSection) elements.resultsSection.classList.remove('hidden');
    if (elements.errorState) elements.errorState.classList.remove('hidden');
    if (elements.answerContainer) elements.answerContainer.classList.add('hidden');
    if (elements.loadingState) elements.loadingState.classList.add('hidden');
}

// Monitor connection status
function startHealthMonitor() {
    setInterval(async () => {
        try {
            await callAPI('/health');
            updateStatus('Online', true);
        } catch (error) {
            updateStatus('Offline', false);
        }
    }, 30000); // Check every 30 seconds
}

// Start monitoring after initial load
setTimeout(startHealthMonitor, 5000);

// Add some extra styling
const extraStyles = document.createElement('style');
extraStyles.textContent = `
    .quick-search-item {
        padding: 1rem;
        border-bottom: 1px solid var(--border-color);
        cursor: pointer;
        transition: background 0.3s;
    }
    
    .quick-search-item:hover {
        background: var(--bg-tertiary);
    }
    
    .quick-search-item strong {
        color: var(--primary-color);
    }
    
    .excerpt {
        color: var(--text-tertiary);
        font-size: 0.9rem;
        margin-top: 0.25rem;
    }
    
    .section-details {
        line-height: 1.8;
    }
    
    .section-content {
        margin: 1.5rem 0;
        padding: 1rem;
        background: var(--bg-secondary);
        border-radius: 8px;
    }
    
    .keywords, .references {
        display: flex;
        flex-wrap: wrap;
        gap: 0.5rem;
        margin-top: 0.5rem;
    }
    
    .keyword, .reference {
        padding: 0.25rem 0.75rem;
        background: var(--bg-tertiary);
        border-radius: 12px;
        font-size: 0.85rem;
    }
    
    .relevance-high { color: var(--success-color); }
    .relevance-medium { color: var(--warning-color); }
    .relevance-low { color: var(--text-tertiary); }
    
    .no-sources {
        text-align: center;
        color: var(--text-tertiary);
        font-style: italic;
        padding: 2rem;
    }
    
    .section-ref {
        color: var(--primary-color);
        cursor: pointer;
        text-decoration: underline;
    }
    
    .section-ref:hover {
        color: var(--accent-color);
    }
    
    .search-btn:disabled {
        opacity: 0.7;
        cursor: not-allowed;
        transform: none;
    }
    
    .search-btn:disabled:hover {
        transform: none;
        box-shadow: var(--shadow-md);
    }
    
    .error-state {
        background: #fef2f2;
        border: 1px solid #fecaca;
        border-radius: 8px;
        padding: 2rem;
        text-align: center;
        color: var(--error-color);
    }
    
    .error-state svg {
        margin-bottom: 1rem;
        color: var(--error-color);
    }
`;
document.head.appendChild(extraStyles);