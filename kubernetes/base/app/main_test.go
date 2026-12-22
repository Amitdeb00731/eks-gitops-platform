package main

import (
	"io"
	"net/http"
	"net/http/httptest"

	"strings"

	"testing"
)

func TestHealthzReturnsOK(t *testing.T) {
	req := httptest.NewRequest(http.MethodGet, "/healthz", nil)
	rec := httptest.NewRecorder()

	newMux().ServeHTTP(rec, req)

	if rec.Code != http.StatusOK {
		t.Fatalf("healthz status = %d, want %d", rec.Code, http.StatusOK)
	}
	body, _ := io.ReadAll(rec.Result().Body)
	if string(body) != "ok\n" {
		t.Fatalf("healthz body = %q, want %q", string(body), "ok\n")
	}
}

func TestRootReportsVersion(t *testing.T) {
	t.Setenv("APP_VERSION", "1.2.3")

	req := httptest.NewRequest(http.MethodGet, "/", nil)
	rec := httptest.NewRecorder()

	newMux().ServeHTTP(rec, req)

	if rec.Code != http.StatusOK {
		t.Fatalf("root status = %d, want %d", rec.Code, http.StatusOK)
	}
	body, _ := io.ReadAll(rec.Result().Body)
	want := "eks-gitops-platform sample app, version 1.2.3\n"
	if string(body) != want {
		t.Fatalf("root body = %q, want %q", string(body), want)
	}
}


// The success-rate gate reads this endpoint, so it must serve and must carry the
// request counter once the app has handled a request.
func TestMetricsEndpointExposesCounter(t *testing.T) {
	mux := newMux()

	// One application request so the counter has a sample to expose.
	mux.ServeHTTP(httptest.NewRecorder(), httptest.NewRequest(http.MethodGet, "/", nil))

	rec := httptest.NewRecorder()
	mux.ServeHTTP(rec, httptest.NewRequest(http.MethodGet, "/metrics", nil))

	if rec.Code != http.StatusOK {
		t.Fatalf("metrics status = %d, want %d", rec.Code, http.StatusOK)
	}
	body, _ := io.ReadAll(rec.Result().Body)
	if !strings.Contains(string(body), "sample_app_requests_total") {
		t.Fatalf("metrics output missing sample_app_requests_total:\n%s", string(body))
	}
}

// With ERROR_RATE at 1 the root path always returns 500, which is how the
// demonstration makes a canary serve yet breach its success-rate metric.
func TestErrorRateInjectsFailures(t *testing.T) {
	t.Setenv("ERROR_RATE", "1")

	req := httptest.NewRequest(http.MethodGet, "/", nil)
	rec := httptest.NewRecorder()

	newMux().ServeHTTP(rec, req)

	if rec.Code != http.StatusInternalServerError {
		t.Fatalf("root status with ERROR_RATE=1 = %d, want %d", rec.Code, http.StatusInternalServerError)
	}
}

