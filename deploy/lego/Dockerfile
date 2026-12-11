# lego holt das Let's-Encrypt-Zertifikat per DNS-01 über die United-Domains-API
FROM golang:1.25-alpine AS build
ARG LEGO_VERSION=v4.35.2
RUN go install github.com/go-acme/lego/v4/cmd/lego@${LEGO_VERSION}

FROM alpine:3
RUN apk add --no-cache ca-certificates tzdata
COPY --from=build /go/bin/lego /usr/local/bin/lego
COPY deploy/lego/zertifikat.sh /usr/local/bin/zertifikat.sh
RUN chmod +x /usr/local/bin/zertifikat.sh
ENTRYPOINT ["/usr/local/bin/zertifikat.sh"]
