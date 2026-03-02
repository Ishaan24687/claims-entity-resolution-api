.PHONY: run test seed lint clean docker-up docker-down

run:
	FLASK_ENV=development flask run --host=0.0.0.0 --port=5000 --reload

test:
	pytest tests/ -v --tb=short

seed:
	python data/generate_test_records.py
	python seed_data.py

lint:
	flake8 app/ tests/ --max-line-length=120

clean:
	find . -type d -name __pycache__ -exec rm -rf {} +
	find . -type f -name "*.pyc" -delete
	rm -rf .pytest_cache .coverage htmlcov

docker-up:
	docker-compose up --build -d

docker-down:
	docker-compose down -v
