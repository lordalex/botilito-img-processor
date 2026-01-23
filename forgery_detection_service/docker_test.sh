#!/bin/bash
# Run tests inside Docker Compose environment

set -e

# Colors
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

print_header() {
    echo -e "\n${BLUE}========================================${NC}"
    echo -e "${BLUE}$1${NC}"
    echo -e "${BLUE}========================================${NC}\n"
}

print_success() {
    echo -e "${GREEN}✓ $1${NC}"
}

print_error() {
    echo -e "${RED}✗ $1${NC}"
}

print_info() {
    echo -e "${YELLOW}ℹ $1${NC}"
}

# Check if docker-compose is available
if ! command -v docker-compose &> /dev/null && ! command -v docker &> /dev/null; then
    print_error "Docker or docker-compose is not installed"
    exit 1
fi

# Use docker compose (v2) or docker-compose (v1)
if docker compose version &> /dev/null; then
    DOCKER_COMPOSE="docker compose"
else
    DOCKER_COMPOSE="docker-compose"
fi

print_header "Forgery Detection API - Docker Tests"

# Parse arguments
COMMAND="${1:-run}"

case "$COMMAND" in
    run)
        print_info "Starting services and running tests..."

        # Start main services
        print_info "Starting forgery-detector and database..."
        $DOCKER_COMPOSE up -d forgery-detector db

        # Wait a bit for services to initialize
        echo -e "\n${YELLOW}Waiting for services to initialize...${NC}"
        sleep 5

        # Check if services are healthy
        if ! $DOCKER_COMPOSE ps | grep -q "forgery-detector.*running"; then
            print_error "forgery-detector service is not running"
            $DOCKER_COMPOSE logs forgery-detector
            exit 1
        fi

        print_success "Services are running"

        # Create test results directory
        mkdir -p test_results

        # Run tests
        print_info "Running test container..."
        $DOCKER_COMPOSE --profile test run --rm tester

        TEST_EXIT_CODE=$?

        if [ $TEST_EXIT_CODE -eq 0 ]; then
            print_success "All tests passed!"
        else
            print_error "Some tests failed (exit code: $TEST_EXIT_CODE)"
        fi

        # Show test results location
        if [ -d "test_results" ] && [ "$(ls -A test_results)" ]; then
            print_info "Test results saved to: ./test_results/"
            ls -lh test_results/
        fi

        exit $TEST_EXIT_CODE
        ;;

    logs)
        print_info "Showing logs..."
        $DOCKER_COMPOSE logs -f forgery-detector
        ;;

    stop)
        print_info "Stopping services..."
        $DOCKER_COMPOSE --profile test down
        print_success "Services stopped"
        ;;

    clean)
        print_info "Cleaning up services and volumes..."
        $DOCKER_COMPOSE --profile test down -v
        rm -rf test_results
        print_success "Cleanup complete"
        ;;

    shell)
        print_info "Opening shell in test container..."
        $DOCKER_COMPOSE --profile test run --rm --entrypoint /bin/bash tester
        ;;

    quick)
        print_info "Running quick test (without full cleanup)..."

        # Check if services are already running
        if ! $DOCKER_COMPOSE ps | grep -q "forgery-detector.*running"; then
            print_info "Starting services..."
            $DOCKER_COMPOSE up -d forgery-detector db
            sleep 5
        else
            print_success "Services already running"
        fi

        # Run tests
        mkdir -p test_results
        $DOCKER_COMPOSE --profile test run --rm tester
        ;;

    build)
        print_info "Building containers..."
        $DOCKER_COMPOSE build forgery-detector
        $DOCKER_COMPOSE --profile test build tester
        print_success "Build complete"
        ;;

    status)
        print_info "Service status:"
        $DOCKER_COMPOSE ps
        echo ""
        print_info "Networks:"
        docker network ls | grep forgery || echo "No forgery networks found"
        ;;

    help|--help|-h)
        cat << EOF
Usage: $0 [COMMAND]

Commands:
    run       Start services and run full test suite (default)
    quick     Run tests on already-running services
    logs      Show forgery-detector logs
    stop      Stop all services
    clean     Stop services and remove volumes
    shell     Open bash shell in test container
    build     Build Docker images
    status    Show service status
    help      Show this help message

Examples:
    $0                # Run full test suite
    $0 quick          # Quick test (services already running)
    $0 logs           # View service logs
    $0 clean          # Clean up everything

Notes:
    - Tests run inside Docker network with service name 'forgery-detector'
    - Test results are saved to ./test_results/
    - Services are accessible at http://localhost:9000 from host

EOF
        exit 0
        ;;

    *)
        print_error "Unknown command: $COMMAND"
        echo "Run '$0 help' for usage information"
        exit 1
        ;;
esac
