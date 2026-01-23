# Testing Quick Reference

## 🚀 Run Tests in Docker (Recommended)

```bash
# Full test suite
./docker_test.sh

# Quick test (services already running)
./docker_test.sh quick

# View logs
./docker_test.sh logs

# Clean up
./docker_test.sh clean
```

## 📊 What Gets Tested

- ✅ Server health check
- ✅ Job submission (base64)
- ✅ Job status polling
- ✅ Result validation
- ✅ Image URL verification (ensures no QR code issue!)
- ✅ Synchronous detection endpoint

## 📁 Files

- **docker_test.sh** - Main test runner for Docker
- **test_api.py** - Comprehensive Python test suite
- **create_test_image.py** - Test image generator
- **Dockerfile.test** - Test container definition
- **TEST_GUIDE.md** - Complete documentation

## 🔧 Test Configuration

Tests run inside Docker network with these settings:

- **Service URL**: `http://forgery-detector:8000` (internal)
- **Host URL**: `http://localhost:9000` (external)
- **Network**: `forgery-net`
- **Results**: `./test_results/`

## 🐛 Troubleshooting

```bash
# Check service status
./docker_test.sh status

# View service logs
./docker_test.sh logs

# Open shell in test container
./docker_test.sh shell

# Rebuild images
./docker_test.sh build

# Full cleanup
./docker_test.sh clean
```

## 📝 Manual Testing from Host

```bash
# Start services
docker-compose up -d

# Run tests from host (note port 9000)
SERVER_URL=http://localhost:9000 python3 test_api.py

# Or use shell script
SERVER_URL=http://localhost:9000 ./run_tests.sh
```

## 🎯 Quick Commands

```bash
# Start everything and run tests
./docker_test.sh

# Just start services (no tests)
docker-compose up -d

# Stop services
docker-compose down

# View API docs
open http://localhost:9000/docs
```

---

For detailed information, see **TEST_GUIDE.md**
