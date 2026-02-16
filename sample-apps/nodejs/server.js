const express = require('express');

const app = express();
const PORT = process.env.PORT || 8080;

// Track server start time for uptime calculation
const startTime = Date.now();

// Middleware to parse JSON
app.use(express.json());

// Health endpoint - required for Azure Container Apps
app.get('/health', (req, res) => {
  res.status(200).json({
    status: 'healthy',
    uptime: Math.floor((Date.now() - startTime) / 1000),
    timestamp: new Date().toISOString()
  });
});

// Readiness endpoint
app.get('/ready', (req, res) => {
  res.status(200).json({
    ready: true,
    timestamp: new Date().toISOString()
  });
});

// Root endpoint - simple response for load testing
app.get('/', (req, res) => {
  res.status(200).json({
    message: 'ACA Sample Application',
    version: '1.0.0',
    timestamp: new Date().toISOString()
  });
});

// Simulate work endpoint - configurable latency for testing
app.get('/api/work', (req, res) => {
  const delay = parseInt(req.query.delay) || 10;
  const maxDelay = Math.min(delay, 5000); // Cap at 5 seconds
  
  setTimeout(() => {
    res.status(200).json({
      processed: true,
      delay_ms: maxDelay,
      timestamp: new Date().toISOString()
    });
  }, maxDelay);
});

// CPU-intensive endpoint for stress testing
app.get('/api/compute', (req, res) => {
  const iterations = parseInt(req.query.iterations) || 10000;
  const maxIterations = Math.min(iterations, 1000000);
  
  let result = 0;
  for (let i = 0; i < maxIterations; i++) {
    result += Math.sqrt(i) * Math.sin(i);
  }
  
  res.status(200).json({
    result: result,
    iterations: maxIterations,
    timestamp: new Date().toISOString()
  });
});

// Error simulation endpoint
app.get('/api/error', (req, res) => {
  const rate = parseFloat(req.query.rate) || 0.1;
  
  if (Math.random() < rate) {
    res.status(500).json({
      error: 'Simulated error',
      rate: rate,
      timestamp: new Date().toISOString()
    });
  } else {
    res.status(200).json({
      success: true,
      rate: rate,
      timestamp: new Date().toISOString()
    });
  }
});

// Start server
app.listen(PORT, '0.0.0.0', () => {
  console.log(`Server running on port ${PORT}`);
  console.log(`Health check: http://localhost:${PORT}/health`);
});
