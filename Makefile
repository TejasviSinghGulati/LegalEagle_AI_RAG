.PHONY: help install format lint type-check test dev clean setup-dev

# Default target
help: ## Show available commands
	@echo "LegalEagle AI Development Commands"
	@echo "================================="
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | sort | awk 'BEGIN {FS = ":.*?## "}; {printf "\033[36m%-20s\033[0m %s\n", $$1, $$2}'

# Environment setup
setup-dev: ## Set up development environment
	@echo "Setting up development environment..."
	cd backend && python -m venv venv
	cd backend && source venv/bin/activate && pip install --upgrade pip
	cd backend && source venv/bin/activate && pip install -r requirements.txt
	cd backend && source venv/bin/activate && pip install -r requirements-dev.txt
	@echo "Installing pre-commit hooks..."
	cd backend && source venv/bin/activate && pre-commit install
	@echo "Development environment ready!"

install: ## Install dependencies only
	cd backend && pip install -r requirements.txt
	cd backend && pip install -r requirements-dev.txt

# Code quality
format: ## Format all code
	@echo "Formatting Python code..."
	cd backend && black .
	cd backend && isort .
	@echo "Formatting frontend code..."
	prettier --write frontend/*.{js,html,css}
	@echo "Code formatted successfully!"

lint: ## Lint all code
	@echo "Linting Python code..."
	cd backend && ruff check .
	cd backend && pylint --recursive=y .
	@echo "Linting JavaScript code..."
	cd frontend && eslint *.js
	@echo "All linting checks passed!"

type-check: ## Run type checking
	@echo "Running type checking..."
	cd backend && mypy .
	@echo "Type checking completed!"

check-all: format lint type-check ## Run all code quality checks

# Testing  
test: ## Run tests
	@echo "Running tests..."
	cd backend && python -m pytest tests/ -v --cov=. --cov-report=html
	@echo "Tests completed!"

test-quick: ## Run tests without coverage
	cd backend && python -m pytest tests/ -v

# Development
dev: ## Start development server
	@echo "Starting LegalEagle AI development server..."
	cd backend && python run_app.py

dev-ollama: ## Start Ollama and development server
	@echo "Starting Ollama service..."
	ollama serve &
	sleep 5
	@echo "Pulling required model..."
	ollama pull llama3.2:3b
	$(MAKE) dev

# Maintenance
clean: ## Clean generated files
	@echo "Cleaning up..."
	find . -type f -name "*.pyc" -delete
	find . -type d -name "__pycache__" -exec rm -rf {} +
	find . -type d -name ".mypy_cache" -exec rm -rf {} +
	find . -name "*.log" -delete
	rm -rf backend/htmlcov/
	rm -rf backend/.coverage
	@echo "Cleanup completed!"

clean-data: ## Clean data directories (be careful!)
	@echo "WARNING: This will delete all processed data!"
	@read -p "Are you sure? [y/N] " -n 1 -r; \
	if [[ $$REPLY =~ ^[Yy]$$ ]]; then \
		rm -rf backend/data/processed/; \
		rm -rf backend/data/chroma_db/; \
		echo "\nData directories cleaned!"; \
	else \
		echo "\nCancelled."; \
	fi

# Docker support (optional)
docker-build: ## Build Docker image
	docker build -t legaleeagle-ai .

docker-run: ## Run in Docker container
	docker run -p 5000:5000 legaleeagle-ai

# Documentation
docs: ## Generate documentation
	cd backend && sphinx-build -b html docs/ docs/_build/html
	@echo "Documentation built in backend/docs/_build/html/"

# Pre-commit
pre-commit: ## Run pre-commit hooks manually
	cd backend && pre-commit run --all-files