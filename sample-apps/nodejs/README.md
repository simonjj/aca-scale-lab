# ACA Sample Node.js Application

A minimal Express.js application for validating the Azure Container Apps Performance Testing Harness.

## Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/` | GET | Root endpoint - returns app info |
| `/health` | GET | Health check endpoint (required for ACA) |
| `/ready` | GET | Readiness probe endpoint |
| `/api/work?delay=N` | GET | Simulates work with configurable delay (ms) |
| `/api/compute?iterations=N` | GET | CPU-intensive computation |
| `/api/error?rate=N` | GET | Simulates errors at specified rate (0-1) |

## Local Development

```bash
npm install
npm start
```

Server runs on port 8080 by default. Override with `PORT` environment variable.

## Docker Build

```bash
docker build -t aca-sample-nodejs .
docker run -p 8080:8080 aca-sample-nodejs
```

## Test Endpoints

```bash
curl http://localhost:8080/health
curl http://localhost:8080/api/work?delay=100
curl http://localhost:8080/api/compute?iterations=50000
```
