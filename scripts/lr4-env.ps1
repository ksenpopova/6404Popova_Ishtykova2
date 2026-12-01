# в КАЖДОЙ новой вкладке PowerShell: . ./scripts/lr4-env.ps1
$env:JWT_SECRET_KEY = 'lr4-local-demo-secret-change-for-real-use'
$env:AGENT_REGISTRATION_CODE = 'lr4-agent-code'
$env:RABBITMQ_URL = 'amqp://guest:guest@127.0.0.1:5672/'
$env:NOTIFICATION_FORMAT = 'pickle'
$env:PYTHONIOENCODING = 'utf-8'
if (-not $env:DATABASE_URL) {
    $env:DATABASE_URL = 'postgresql://postgres:1234@localhost:5432/insurance_db'
}

# Portable RabbitMQ: only environment variables; start the broker manually.
$lr4RabbitRoot = Join-Path $env:LOCALAPPDATA 'TechSP-LR4'
$env:ERLANG_HOME = Join-Path $lr4RabbitRoot 'erlang'
$env:RABBITMQ_BASE = Join-Path $lr4RabbitRoot 'data-5672'
$env:RABBITMQ_NODENAME = 'techsp_lr4_5672@localhost'
$env:RABBITMQ_NODE_PORT = '5672'
$env:RABBITMQ_DIST_PORT = '25672'
$env:RABBITMQ_CONFIG_FILE = Join-Path $lr4RabbitRoot 'lr4-rabbitmq-5672'
$env:RABBITMQ_ENABLED_PLUGINS_FILE = Join-Path $lr4RabbitRoot 'enabled_plugins-5672'
