# Build a static binary, then ship it on distroless static as a non-root user.
# The runtime image has no shell and no package manager, so the Trivy attack
# surface is close to zero and the container cannot be used as a foothold.

# Build with a pinned Go toolchain so the standard library compiled into the
# binary is reproducible and carries the latest security fixes. The Trivy stdlib
# gate fails the pipeline when this falls behind, which is how we caught the 1.24
# toolchain. The patch version is pinned, not a floating 1.27 tag, so the same
# commit always produces the same binary and the scan result is deterministic:
# bumping the Go version becomes a reviewed commit, not a silent registry re-tag.
FROM golang:1.27.4 AS build
WORKDIR /src
COPY go.mod ./
RUN go mod download
COPY . .
RUN CGO_ENABLED=0 GOOS=linux go build -trimpath -ldflags="-s -w" -o /out/app .

FROM gcr.io/distroless/static-debian12:nonroot
COPY --from=build /out/app /app
EXPOSE 8080
# Use the distroless nonroot UID/GID numerically, not the name. With a named
# user the kubelet cannot verify the container is non-root under
# runAsNonRoot: true and rejects the pod with CreateContainerConfigError.
USER 65532:65532
ENTRYPOINT ["/app"]
