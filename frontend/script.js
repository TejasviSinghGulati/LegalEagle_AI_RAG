/**
 * LegalEagle AI Frontend
 * Clean, type-safe JavaScript with proper error handling
 */

const API_BASE_URL = 'http://127.0.0.1:5000';
const REQUEST_TIMEOUT = 120000; // 2 minutes for LLM responses

// Type definitions for better code clarity
/**
 * @typedef {Object} QueryResponse
 * @property {boolean} success
 * @property {Object} data
 * @property {string} timestamp
 */

/**
 * @typedef {Object} SearchResult
 * @property {string} section_number
 * @property {string} section_title
 * @property {string} excerpt
 * @property {number} score
 */

class LegalEagleApp {
    constructor() {
        this.elements = this.initializeElements();
        this.state = {
            isSearching: false,
            currentQuery: '',
            retryCount: 0
        };
        
        this.init();
    }

    initializeElements() {
        const elementIds = [
            'queryInput', 'searchBtn', 'useReranking', 'searchType',
            'resultsSection', 'loadingState', 'answerContainer', 
            'answerContent', 'sourcesContainer', 'errorState',
            'errorMessage', 'searchMethod', 'quickSearchResults',
            'quickSearchContainer', 'totalSections', 'totalChunks',
            'systemStatus', 'sectionModal', 'modalTitle', 'modalBody',
            'modalClose'
        ];

        return elementIds.reduce((acc, id) => {
            acc[id] = document.getElementById(id);
            return acc;
        }, {});
    }

    async init() {
        try {
            await this.checkHealth();
            await this.loadStats();
            this.setupEventListeners();
            this.elements.queryInput?.focus();
            console.log('LegalEagle AI initialized successfully');
        } catch (error) {
            console.error('Initialization failed:', error);
            this.showError('Failed to connect to backend. Ensure server is running on port 5000.');
        }
    }

    setupEventListeners() {
        // Search functionality
        this.elements.searchBtn?.addEventListener('click', () => this.handleSearch());
        this.elements.queryInput?.addEventListener('keypress', (e) => {
            if (e.key === 'Enter' && !e.shiftKey) {
                e.preventDefault();
                this.handleSearch();
            }
        });

        // Debounced search suggestions
        let searchTimeout;
        this.elements.queryInput?.addEventListener('input', (e) => {
            clearTimeout(searchTimeout);
            const query = e.target.value.trim();
            
            if (query.length > 2) {
                searchTimeout = setTimeout(() => this.performQuickSearch(query), 500);
            } else {
                this.hideQuickSearch();
            }
        });

        // Example query buttons
        document.querySelectorAll('.example-btn').forEach(btn => {
            btn.addEventListener('click', (e) => {
                const query = e.target.dataset.query;
                if (this.elements.queryInput) {
                    this.elements.queryInput.value = query;
                    this.handleSearch();
                }
            });
        });

        // Modal controls
        this.elements.modalClose?.addEventListener('click', () => this.closeModal());
        this.elements.sectionModal?.addEventListener('click', (e) => {
            if (e.target === this.elements.sectionModal) {
                this.closeModal();
            }
        });
    }

    /**
     * Make API calls with proper error handling and retry logic
     * @param {string} endpoint 
     * @param {Object} options 
     * @returns {Promise<Object>}
     */
    async apiCall(endpoint, options = {}) {
        const url = `${API_BASE_URL}${endpoint}`;
        const config = {
            timeout: REQUEST_TIMEOUT,
            headers: {
                'Content-Type': 'application/json',
                'Accept': 'application/json'
            },
            ...options
        };

        const controller = new AbortController();
        const timeoutId = setTimeout(() => controller.abort(), config.timeout);

        try {
            const response = await fetch(url, {
                ...config,
                signal: controller.signal
            });

            clearTimeout(timeoutId);

            if (!response.ok) {
                throw new Error(`HTTP ${response.status}: ${response.statusText}`);
            }

            const data = await response.json();
            this.state.retryCount = 0;
            return data;

        } catch (error) {
            clearTimeout(timeoutId);
            
            if (error.name === 'AbortError') {
                throw new Error('Request timed out - LLM is taking too long');
            }
            
            if (error.message.includes('Failed to fetch')) {
                if (this.state.retryCount < 3) {
                    this.state.retryCount++;
                    console.log(`Retrying request (${this.state.retryCount}/3)...`);
                    await new Promise(resolve => setTimeout(resolve, 2000));
                    return this.apiCall(endpoint, options);
                }
                throw new Error('Cannot connect to server');
            }
            
            throw error;
        }
    }

    async checkHealth() {
        try {
            const data = await this.apiCall('/health');
            this.updateSystemStatus(data.status === 'healthy' ? 'Online' : 'Loading', 
                                   data.status === 'healthy');
        } catch (error) {
            this.updateSystemStatus('Offline', false);
            throw error;
        }
    }

    async loadStats() {
        try {
            const data = await this.apiCall('/api/stats');
            if (data.success && data.stats) {
                this.updateStat('totalSections', data.stats.total_sections || 0);
                this.updateStat('totalChunks', data.stats.total_chunks || 0);
            }
        } catch (error) {
            console.error('Failed to load stats:', error);
            this.updateStat('totalSections', '-');
            this.updateStat('totalChunks', '-');
        }
    }

    updateStat(elementKey, value) {
        if (this.elements[elementKey]) {
            this.elements[elementKey].textContent = value;
        }
    }

    updateSystemStatus(status, isOnline) {
        const statusElement = this.elements.systemStatus;
        if (!statusElement) return;

        const statusDot = statusElement.querySelector('.status-dot');
        const statusText = statusElement.querySelector('span:last-child');

        if (statusText) statusText.textContent = status;
        
        if (statusDot) {
            statusDot.classList.toggle('active', isOnline);
        }
        
        statusElement.style.color = isOnline ? 'var(--success-color)' : 'var(--error-color)';
    }

    async handleSearch() {
        const query = this.elements.queryInput?.value?.trim();
        
        if (!query) {
            this.showError('Please enter a question');
            return;
        }

        if (this.state.isSearching) return;

        this.state.isSearching = true;
        this.state.currentQuery = query;
        
        this.setSearchButtonState(true);
        this.hideQuickSearch();
        this.showLoading();

        try {
            const useReranking = this.elements.useReranking?.checked ?? true;
            
            const data = await this.apiCall('/api/query', {
                method: 'POST',
                body: JSON.stringify({
                    question: query,
                    use_reranking: useReranking
                })
            });

            if (data.success) {
                this.displayResults(data.data);
            } else {
                this.showError(data.error || 'Query failed');
            }

        } catch (error) {
            console.error('Search error:', error);
            this.showError(error.message || 'Search failed');
        } finally {
            this.state.isSearching = false;
            this.setSearchButtonState(false);
            this.hideLoading();
        }
    }

    async performQuickSearch(query) {
        try {
            const searchType = this.elements.searchType?.value || 'hybrid';
            const data = await this.apiCall('/api/search', {
                method: 'POST',
                body: JSON.stringify({
                    query,
                    search_type: searchType,
                    limit: 3
                })
            });

            if (data.success && data.results?.length > 0) {
                this.showQuickSearchResults(data.results);
            } else {
                this.hideQuickSearch();
            }
        } catch (error) {
            console.error('Quick search failed:', error);
            this.hideQuickSearch();
        }
    }

    setSearchButtonState(isLoading) {
        if (!this.elements.searchBtn) return;
        
        this.elements.searchBtn.disabled = isLoading;
        this.elements.searchBtn.innerHTML = isLoading 
            ? 'Searching...' 
            : `<svg width="20" height="20" viewBox="0 0 20 20" fill="none">
                <circle cx="9" cy="9" r="7" stroke="currentColor" stroke-width="2"/>
                <path d="M14 14L18 18" stroke="currentColor" stroke-width="2" stroke-linecap="round"/>
               </svg>
               Search`;
    }

    displayResults(data) {
        if (!data) return;

        // Update search method display
        if (this.elements.searchMethod) {
            this.elements.searchMethod.textContent = data.search_method || 'hybrid';
        }

        // Format and display answer
        const formattedAnswer = this.formatAnswer(data.answer);
        if (this.elements.answerContent) {
            this.elements.answerContent.innerHTML = formattedAnswer;
        }

        // Display sources
        this.displaySources(data.sources || []);

        // Show results section
        this.showSection('answerContainer');
        this.hideSection('errorState');
        
        // Smooth scroll to results
        this.elements.resultsSection?.scrollIntoView({ 
            behavior: 'smooth', 
            block: 'start' 
        });
    }

    formatAnswer(answer) {
        if (!answer) return 'No answer available';

        // Highlight IPC section references
        let formatted = answer.replace(
            /\[Section (\d+[A-Z]?)\]/g,
            '<strong class="section-ref" data-section="$1">[Section $1]</strong>'
        );

        // Convert line breaks to paragraphs
        const paragraphs = formatted.split('\n\n').filter(p => p.trim());
        return paragraphs.map(p => `<p>${p.trim()}</p>`).join('');
    }

    displaySources(sources) {
        if (!this.elements.sourcesContainer) return;

        this.elements.sourcesContainer.innerHTML = '';

        if (!sources.length) {
            this.elements.sourcesContainer.innerHTML = 
                '<p class="no-sources">No sources found</p>';
            return;
        }

        sources.forEach(source => {
            const card = this.createSourceCard(source);
            this.elements.sourcesContainer.appendChild(card);
        });
    }

    createSourceCard(source) {
        const card = document.createElement('div');
        card.className = 'source-card';
        card.onclick = () => this.getSectionDetails(source.section);

        const relevancePercent = Math.round((source.relevance_score || 0) * 100);
        const relevanceClass = source.relevance_score > 0.7 ? 'high' :
                              source.relevance_score > 0.4 ? 'medium' : 'low';

        card.innerHTML = `
            <div class="source-section">Section ${source.section || 'Unknown'}</div>
            <div class="source-title">${source.title || 'No title available'}</div>
            <div class="source-score relevance-${relevanceClass}">
                Relevance: ${relevancePercent}%
            </div>
        `;

        return card;
    }

    showQuickSearchResults(results) {
        if (!this.elements.quickSearchContainer) return;

        this.elements.quickSearchContainer.innerHTML = '';

        results.forEach(result => {
            const item = document.createElement('div');
            item.className = 'quick-search-item';
            item.innerHTML = `
                <strong>Section ${result.section_number || 'Unknown'}</strong> - ${result.section_title || 'No title'}
                <p class="excerpt">${result.excerpt || 'No excerpt available'}</p>
            `;
            item.onclick = () => {
                if (this.elements.queryInput) {
                    this.elements.queryInput.value = `Tell me about Section ${result.section_number}`;
                    this.handleSearch();
                }
            };
            
            this.elements.quickSearchContainer.appendChild(item);
        });

        this.showSection('quickSearchResults');
    }

    async getSectionDetails(sectionNumber) {
        if (!sectionNumber) return;

        try {
            const data = await this.apiCall(`/api/section/${sectionNumber}`);
            if (data.success) {
                this.showSectionModal(data.section);
            } else {
                this.showError(`Could not find Section ${sectionNumber}`);
            }
        } catch (error) {
            console.error('Section details error:', error);
            this.showError('Failed to load section details');
        }
    }

    showSectionModal(section) {
        if (!this.elements.modalTitle || !this.elements.modalBody) return;

        this.elements.modalTitle.textContent = 
            `Section ${section.section_number} - ${section.section_title}`;

        this.elements.modalBody.innerHTML = `
            <div class="section-details">
                <p><strong>Chapter:</strong> ${section.chapter} - ${section.chapter_title}</p>
                <div class="section-content">
                    <h4>Full Text:</h4>
                    <p>${section.content}</p>
                </div>
                ${this.renderKeywords(section.keywords)}
                ${this.renderCrossReferences(section.cross_references)}
            </div>
        `;

        this.showSection('sectionModal');
    }

    renderKeywords(keywords) {
        if (!keywords || keywords.length === 0) return '';
        
        const keywordList = Array.isArray(keywords) ? keywords : 
                           keywords.split(',').map(k => k.trim()).filter(k => k);
        
        if (keywordList.length === 0) return '';

        const keywordTags = keywordList
            .map(keyword => `<span class="keyword">${keyword}</span>`)
            .join('');

        return `
            <div class="section-keywords">
                <h4>Keywords:</h4>
                <div class="keywords">${keywordTags}</div>
            </div>
        `;
    }

    renderCrossReferences(references) {
        if (!references || references.length === 0) return '';
        
        const refList = Array.isArray(references) ? references :
                        references.split(',').map(r => r.trim()).filter(r => r);
        
        if (refList.length === 0) return '';

        const refTags = refList
            .map(ref => `<span class="reference">Section ${ref}</span>`)
            .join('');

        return `
            <div class="section-references">
                <h4>Cross References:</h4>
                <div class="references">${refTags}</div>
            </div>
        `;
    }

    // UI State Management
    showSection(sectionKey) {
        this.elements[sectionKey]?.classList.remove('hidden');
        if (sectionKey !== 'loadingState') {
            this.elements.resultsSection?.classList.remove('hidden');
        }
    }

    hideSection(sectionKey) {
        this.elements[sectionKey]?.classList.add('hidden');
    }

    showLoading() {
        this.showSection('loadingState');
        this.hideSection('answerContainer');
        this.hideSection('errorState');
    }

    hideLoading() {
        this.hideSection('loadingState');
    }

    showError(message) {
        console.error('Error:', message);
        if (this.elements.errorMessage) {
            this.elements.errorMessage.textContent = message;
        }
        this.showSection('errorState');
        this.hideSection('answerContainer');
    }

    hideQuickSearch() {
        this.hideSection('quickSearchResults');
    }

    closeModal() {
        this.hideSection('sectionModal');
    }
}

// Initialize app when DOM is ready
document.addEventListener('DOMContentLoaded', () => {
    new LegalEagleApp();
});

// Health monitoring
setInterval(async () => {
    try {
        const response = await fetch(`${API_BASE_URL}/health`);
        const data = await response.json();
        
        const app = window.legalEagleApp;
        if (app) {
            app.updateSystemStatus(
                data.status === 'healthy' ? 'Online' : 'Loading',
                data.status === 'healthy'
            );
        }
    } catch (error) {
        console.warn('Health check failed:', error);
    }
}, 30000);