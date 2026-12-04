# Contributing to openQA-automated-job-fix

Thank you for your interest in contributing! We welcome bug reports, feature requests, and pull requests.

## Code of Conduct
By participating in this project, you agree to abide by basic professional standards: be respectful, collaborative, and constructive.

## Development Workflow

1.  **Fork the Repository:** Create your own fork and branch off `main`.
2.  **Environment Setup:** Run `./run.sh` to initialize the `.venv` and install all dependencies (including dev dependencies like `pytest` and `black`).
3.  **Code Style:** We use `black` for code formatting and `flake8` for linting. Please ensure your code passes both before submitting a PR.
    ```bash
    black openqa_fixer tests
    flake8 openqa_fixer tests
    ```
4.  **Testing:** All new features or bug fixes must include unit tests. Run the test suite via:
    ```bash
    pytest tests/
    ```
5.  **Architectural Compliance:** Review `GEMINI.md` and `ARCHITECTURE.md`. This project strictly enforces zero-trust sanitization and robust fallback patterns. Do not bypass the DataSanitizer for any network or filesystem I/O.

## Submitting a Pull Request
- Provide a clear, descriptive title.
- Detail the problem being solved and how your patch addresses it.
- Ensure the CI pipeline (GitHub Actions) passes successfully.