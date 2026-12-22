// A small, honest HTTP service for the GitOps demo. It serves a greeting on "/"

// and a readiness and liveness probe on "/healthz", reads its version from the
// environment so a deployment can change what it reports without a rebuild, and
// exposes Prometheus metrics on "/metrics". Its only job is to be built, scanned,
// signed, delivered by ArgoCD and observed, so the platform's controls can be
// shown working on a real workload.

// and a readiness and liveness probe on "/healthz", and reads its version from
// the environment so a deployment can change what it reports without a rebuild.
// Its only job is to be built, scanned, signed, delivered by ArgoCD and observed,
// so the platform's controls can be shown working on a real workload.

package main

import (
	"context"
	"errors"
	"fmt"
	"log"

	"math/rand/v2"
	"net/http"
	"os"
	"os/signal"
	"strconv"
	"syscall"
	"time"

	"github.com/prometheus/client_golang/prometheus"
	"github.com/prometheus/client_golang/prometheus/promauto"
	"github.com/prometheus/client_golang/prometheus/promhttp"
)

// httpRequests counts handled requests by path and response code, so the canary
// analysis can compute a real success rate per revision from /metrics instead of
// a synthetic health check. It is registered once at package scope because
// newMux may be called more than once (the tests do), and a second registration
// of the same collector would panic.
var httpRequests = promauto.NewCounterVec(
	prometheus.CounterOpts{
		Name: "sample_app_requests_total",
		Help: "Total HTTP requests handled, labelled by path and response code.",
	},
	[]string{"path", "code"},

	"net/http"
	"os"
	"os/signal"
	"syscall"
	"time"

)

// version is reported on the root path. A deployment sets APP_VERSION; the
// default keeps local runs honest about being unversioned.
func version() string {
	if v := os.Getenv("APP_VERSION"); v != "" {
		return v
	}
	return "dev"
}


// errorRate is the fraction of root requests the app answers with a 500, set by
// ERROR_RATE between 0 and 1. It is the lever the Phase 5 demonstration uses to
// make a canary serve but breach its success-rate metric, which is the failure
// the Prometheus gate must catch. It defaults to zero, so a normal revision
// never injects errors. An unparseable or out-of-range value is clamped.
func errorRate() float64 {
	v := os.Getenv("ERROR_RATE")
	if v == "" {
		return 0
	}
	r, err := strconv.ParseFloat(v, 64)
	if err != nil || r < 0 {
		return 0
	}
	if r > 1 {
		return 1
	}
	return r
}

// statusRecorder captures the response code so the metrics middleware can label
// the counter, without otherwise changing the response the client receives.
type statusRecorder struct {
	http.ResponseWriter
	code int
}

func (s *statusRecorder) WriteHeader(code int) {
	s.code = code
	s.ResponseWriter.WriteHeader(code)
}

// instrument wraps a handler so every call increments the request counter under
// its path and final status code. The /metrics endpoint is deliberately left
// unwrapped, so scrape traffic does not dilute the success rate the canary gate
// measures.
func instrument(path string, next http.HandlerFunc) http.HandlerFunc {
	return func(w http.ResponseWriter, r *http.Request) {
		rec := &statusRecorder{ResponseWriter: w, code: http.StatusOK}
		next(rec, r)
		httpRequests.WithLabelValues(path, strconv.Itoa(rec.code)).Inc()
	}
}


// newMux builds the HTTP routes. It is separated from main so the tests can
// exercise the handlers without binding a port.
func newMux() *http.ServeMux {
	mux := http.NewServeMux()


	mux.HandleFunc("/healthz", instrument("/healthz", func(w http.ResponseWriter, r *http.Request) {
		w.WriteHeader(http.StatusOK)
		fmt.Fprintln(w, "ok")
	}))

	rate := errorRate()
	mux.HandleFunc("/", instrument("/", func(w http.ResponseWriter, r *http.Request) {
		// Injected failure for the success-rate demonstration. Readiness and
		// liveness use /healthz, which always returns ok, so an erroring revision
		// still becomes Ready and reaches the analysis gate: exactly the "serves
		// but breaches its metric" case the gate exists to catch.
		if rate > 0 && rand.Float64() < rate {
			http.Error(w, "injected error", http.StatusInternalServerError)
			return
		}
		fmt.Fprintf(w, "eks-gitops-platform sample app, version %s\n", version())
	}))

	// The scrape endpoint for Prometheus, serving the default registry (the
	// counter above plus Go and process metrics).
	mux.Handle("/metrics", promhttp.Handler())

	mux.HandleFunc("/healthz", func(w http.ResponseWriter, r *http.Request) {
		w.WriteHeader(http.StatusOK)
		fmt.Fprintln(w, "ok")
	})

	mux.HandleFunc("/", func(w http.ResponseWriter, r *http.Request) {
		fmt.Fprintf(w, "eks-gitops-platform sample app, version %s\n", version())
	})


	return mux
}

func main() {
	addr := ":8080"
	if p := os.Getenv("PORT"); p != "" {
		addr = ":" + p
	}

	// Timeouts bound how long a client may hold a connection open, which closes
	// off the Slowloris class of slow-client attacks. Without them a few idle
	// connections can tie the server up.
	srv := &http.Server{
		Addr:              addr,
		Handler:           newMux(),
		ReadHeaderTimeout: 5 * time.Second,
		ReadTimeout:       10 * time.Second,
		WriteTimeout:      10 * time.Second,
		IdleTimeout:       60 * time.Second,
	}

	// Kubernetes sends SIGTERM before it removes a pod during a rolling update.
	// Catch it, stop accepting new connections, and drain the in-flight ones so
	// no request is cut off mid-response.
	ctx, stop := signal.NotifyContext(context.Background(), syscall.SIGINT, syscall.SIGTERM)
	defer stop()

	go func() {
		log.Printf("sample app %s listening on %s", version(), addr)
		if err := srv.ListenAndServe(); err != nil && !errors.Is(err, http.ErrServerClosed) {
			log.Fatalf("listen: %v", err)
		}
	}()

	<-ctx.Done()
	stop()
	log.Println("shutdown signal received, draining connections")

	shutdownCtx, cancel := context.WithTimeout(context.Background(), 10*time.Second)
	defer cancel()
	if err := srv.Shutdown(shutdownCtx); err != nil {
		log.Fatalf("graceful shutdown failed: %v", err)
	}
	log.Println("stopped cleanly")
}
