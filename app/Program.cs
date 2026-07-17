using OpenTelemetry.Logs;
using OpenTelemetry.Metrics;
using OpenTelemetry.Resources;

var builder = WebApplication.CreateBuilder(args);

var resource = ResourceBuilder.CreateDefault()
    .AddService("webapi", serviceVersion: "1.0.0")
    .AddAttributes(new KeyValuePair<string, object>[]
    {
        new("deployment.environment", "local"),
        new("host.name", Environment.MachineName),
    });

builder.Services.AddOpenTelemetry()
    .WithMetrics(metrics => metrics
        .SetResourceBuilder(resource)
        .AddAspNetCoreInstrumentation()
        .AddHttpClientInstrumentation()
        .AddRuntimeInstrumentation()
        .AddProcessInstrumentation()
        .AddPrometheusExporter());

// Logs go to Loki via its native OTLP endpoint; the endpoint and protocol
// come from OTEL_EXPORTER_OTLP_* environment variables in docker-compose.
builder.Logging.AddOpenTelemetry(logging =>
{
    logging.SetResourceBuilder(resource);
    logging.AddOtlpExporter();
});

builder.Services.AddHttpClient();

var app = builder.Build();

app.MapPrometheusScrapingEndpoint(); // exposes /metrics

var summaries = new[]
{
    "Freezing", "Bracing", "Chilly", "Cool", "Mild", "Warm", "Balmy", "Hot", "Sweltering", "Scorching",
};

app.MapGet("/", () => "OpenTelemetry .NET example — try /weatherforecast, /rolldice, /aggregate");

app.MapGet("/weatherforecast", (ILogger<Program> logger) =>
{
    var forecast = Enumerable.Range(1, 5).Select(index => new
    {
        Date = DateOnly.FromDateTime(DateTime.Now.AddDays(index)),
        TemperatureC = Random.Shared.Next(-20, 55),
        Summary = summaries[Random.Shared.Next(summaries.Length)],
    }).ToArray();
    logger.LogInformation("Generated {Count} weather forecasts", forecast.Length);
    return forecast;
});

app.MapGet("/rolldice/{player?}", (string? player, ILogger<Program> logger) =>
{
    var roll = Random.Shared.Next(1, 7);
    logger.LogInformation("{Player} rolled a {Roll}", player ?? "Anonymous", roll);
    return roll;
});

// Calls back into the API over HTTP so the http_client_* panels have data.
app.MapGet("/aggregate", async (IHttpClientFactory factory, ILogger<Program> logger) =>
{
    var client = factory.CreateClient();
    var forecast = await client.GetStringAsync("http://localhost:8080/weatherforecast");
    var roll = await client.GetStringAsync("http://localhost:8080/rolldice/aggregator");
    logger.LogInformation("Aggregated forecast and dice roll {Roll}", roll);
    return new { roll = int.Parse(roll), forecastBytes = forecast.Length };
});

// Deliberately failing endpoint so error-rate and exception panels have data.
app.MapGet("/error", (ILogger<Program> logger) =>
{
    logger.LogError("The /error endpoint was called and is about to throw");
    throw new InvalidOperationException("Simulated failure for the dashboard");
});

app.Run();
