#!/bin/bash
# Comprehensive test runner for Forgery Detection API

set -e

# Colors
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Configuration
SERVER_URL="${SERVER_URL:-http://localhost:8000}"
TIMEOUT=60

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

check_dependencies() {
    print_header "Checking Dependencies"

    if ! command -v python3 &> /dev/null; then
        print_error "python3 is not installed"
        exit 1
    fi
    print_success "python3 found: $(python3 --version)"

    if ! python3 -c "import requests" 2> /dev/null; then
        print_error "requests module not found"
        print_info "Install with: pip install requests"
        exit 1
    fi
    print_success "requests module found"

    if ! python3 -c "import PIL" 2> /dev/null; then
        print_error "PIL/Pillow module not found"
        print_info "Install with: pip install pillow"
        exit 1
    fi
    print_success "Pillow module found"
}

check_server() {
    print_header "Checking Server"

    if curl -s -o /dev/null -w "%{http_code}" "$SERVER_URL/docs" | grep -q "200"; then
        print_success "Server is running at $SERVER_URL"
        return 0
    else
        print_error "Server is not accessible at $SERVER_URL"
        print_info "Start the server with: docker-compose up"
        print_info "Or set SERVER_URL: export SERVER_URL=http://your-server:8000"
        return 1
    fi
}

generate_test_images() {
    print_header "Generating Test Images"

    if [ ! -f "test_image.jpg" ]; then
        print_info "Creating test images..."
        python3 create_test_image.py
        if [ $? -eq 0 ]; then
            print_success "Test images created"
        else
            print_error "Failed to create test images"
            return 1
        fi
    else
        print_success "Test images already exist"
    fi
}

run_python_tests() {
    print_header "Running Python Test Suite"

    if [ -f "test_api.py" ]; then
        python3 test_api.py
        return $?
    else
        print_error "test_api.py not found"
        return 1
    fi
}

run_quick_curl_test() {
    print_header "Quick cURL Test"

    print_info "Submitting test job..."

    # Check if test image exists
    if [ ! -f "test_image.jpg" ]; then
        print_error "test_image.jpg not found"
        return 1
    fi

    # Submit job
    RESPONSE=$(curl -s -X POST "$SERVER_URL/submit_job" \
        -H "Content-Type: application/json" \
        -d "{\"input_data\": \"$(base64 -i test_image.jpg)\", \"is_url\": false}")

    JOB_ID=$(echo "$RESPONSE" | python3 -c "import sys, json; print(json.load(sys.stdin).get('job_id', ''))" 2>/dev/null)

    if [ -z "$JOB_ID" ]; then
        print_error "Failed to submit job"
        echo "Response: $RESPONSE"
        return 1
    fi

    print_success "Job submitted: $JOB_ID"

    # Poll status
    print_info "Polling job status..."
    MAX_ATTEMPTS=30
    ATTEMPT=0

    while [ $ATTEMPT -lt $MAX_ATTEMPTS ]; do
        ATTEMPT=$((ATTEMPT + 1))

        STATUS_RESPONSE=$(curl -s "$SERVER_URL/status/$JOB_ID")
        STATUS=$(echo "$STATUS_RESPONSE" | python3 -c "import sys, json; print(json.load(sys.stdin).get('status', ''))" 2>/dev/null)

        print_info "Attempt $ATTEMPT/$MAX_ATTEMPTS: Status = $STATUS"

        if [ "$STATUS" = "completed" ]; then
            print_success "Job completed!"
            echo "$STATUS_RESPONSE" | python3 -m json.tool | head -50
            return 0
        elif [ "$STATUS" = "failed" ]; then
            print_error "Job failed"
            echo "$STATUS_RESPONSE" | python3 -m json.tool
            return 1
        fi

        sleep 2
    done

    print_error "Timeout waiting for job completion"
    return 1
}

show_usage() {
    cat << EOF
Usage: $0 [COMMAND]

Commands:
    full        Run full Python test suite (default)
    quick       Run quick cURL test
    check       Check dependencies and server only
    images      Generate test images only
    help        Show this help message

Environment Variables:
    SERVER_URL  API server URL (default: http://localhost:8000)
    TIMEOUT     Test timeout in seconds (default: 60)

Examples:
    $0                              # Run full test suite
    $0 quick                         # Run quick cURL test
    SERVER_URL=http://prod:8000 $0  # Test against different server
    $0 check                         # Check setup only

EOF
}

main() {
    COMMAND="${1:-full}"

    case "$COMMAND" in
        full)
            check_dependencies
            if ! check_server; then
                exit 1
            fi
            generate_test_images
            run_python_tests
            exit $?
            ;;
        quick)
            check_dependencies
            if ! check_server; then
                exit 1
            fi
            generate_test_images
            run_quick_curl_test
            exit $?
            ;;
        check)
            check_dependencies
            check_server
            exit $?
            ;;
        images)
            generate_test_images
            exit $?
            ;;
        help|--help|-h)
            show_usage
            exit 0
            ;;
        *)
            print_error "Unknown command: $COMMAND"
            show_usage
            exit 1
            ;;
    esac
}

# Run main function
main "$@"
