param(
    [string]$Paquete = 'empaquetado_hud_2026-10-11',
    [string]$Respaldo = 'distribucion_antes_hud_2026-10-11',
    [string]$Diagnostico = 'diagnostico_exe_hud_2026-10-11.json',
    [string]$Registro = 'instalacion_hud_2026-10-11.json',
    [string]$PruebasSoftware = '56 pruebas afectadas aprobadas'
)
$ErrorActionPreference = 'Stop'
$raizKalixPrueba = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..')).TrimEnd('\')
$destinoKalixPrueba = Join-Path $raizKalixPrueba 'dist\KALIX'
$nuevoKalixPrueba = Join-Path $raizKalixPrueba "kalix_backups\$Paquete\KALIX"
$respaldoKalixPrueba = Join-Path $raizKalixPrueba "kalix_backups\$Respaldo\KALIX"
$diagnosticoKalixPrueba = Join-Path $raizKalixPrueba "kalix_backups\$Diagnostico"
$registroKalixPrueba = Join-Path $raizKalixPrueba "kalix_backups\$Registro"
foreach ($rutaKalixPrueba in @($destinoKalixPrueba, $nuevoKalixPrueba, $respaldoKalixPrueba, $diagnosticoKalixPrueba, $registroKalixPrueba)) {
    $rutaVerificadaKalixPrueba = [IO.Path]::GetFullPath($rutaKalixPrueba)
    if (-not $rutaVerificadaKalixPrueba.StartsWith($raizKalixPrueba + '\', [StringComparison]::OrdinalIgnoreCase)) {
        throw 'La ruta de instalación sale del proyecto.'
    }
}
if (Test-Path -LiteralPath $respaldoKalixPrueba) { throw 'Ya existe el respaldo; no sobrescribirlo.' }
if (-not (Test-Path -LiteralPath (Join-Path $nuevoKalixPrueba 'KALIX.exe'))) { throw 'Falta el EXE nuevo.' }
$informeKalixPrueba = Get-Content -LiteralPath $diagnosticoKalixPrueba -Raw | ConvertFrom-Json
if (-not $informeKalixPrueba.empaquetado -or @($informeKalixPrueba.errores).Count -ne 0) {
    throw 'El paquete nuevo no pasó el diagnóstico.'
}
$procesosKalixPrueba = @(Get-CimInstance Win32_Process -Filter "Name = 'KALIX.exe'" | Where-Object {
    $_.ExecutablePath -ieq (Join-Path $destinoKalixPrueba 'KALIX.exe')
})
if ($procesosKalixPrueba.Count) { throw 'Cerrar primero el KALIX instalado; no sustituir archivos en uso.' }
$datosKalixPrueba = @('.env', 'credentials.json', 'token.json', 'iot_devices.json',
    'kalix_config.json', 'kalix_config.json.bak', 'kalix_logic.db', 'kalix_logic.db-wal',
    'kalix_logic.db-shm', 'kalix_brain', 'kalix_scripts')
$conservadosKalixPrueba = @()
foreach ($nombreKalixPrueba in $datosKalixPrueba) {
    $origenDatosKalixPrueba = Join-Path $destinoKalixPrueba $nombreKalixPrueba
    if (Test-Path -LiteralPath $origenDatosKalixPrueba) {
        $entradaDatosKalixPrueba = Get-Item -LiteralPath $origenDatosKalixPrueba
        Copy-Item -LiteralPath $origenDatosKalixPrueba -Destination $nuevoKalixPrueba -Recurse -Force
        if (-not $entradaDatosKalixPrueba.PSIsContainer) {
            $huellaAnteriorKalixPrueba = (Get-FileHash -LiteralPath $origenDatosKalixPrueba -Algorithm SHA256).Hash
            $huellaNuevaKalixPrueba = (Get-FileHash -LiteralPath (Join-Path $nuevoKalixPrueba $nombreKalixPrueba) -Algorithm SHA256).Hash
            if ($huellaAnteriorKalixPrueba -ne $huellaNuevaKalixPrueba) { throw 'La copia de datos difiere del original.' }
        }
        $conservadosKalixPrueba += $nombreKalixPrueba
    }
}
$manifestKalixPrueba = [ordered]@{
    fecha_local = '2026-10-11'; zona = 'America/Lima'
    cambios = @('Activación de gestos desde HUD', 'Texto de conversación abierta', 'Arranque visible opcional --mostrar', 'VAD de Whisper incluido', 'Respaldo español de voz local por el canal AEC')
    sha256 = (Get-FileHash -LiteralPath (Join-Path $nuevoKalixPrueba 'KALIX.exe') -Algorithm SHA256).Hash
    comprobaciones_software = $PruebasSoftware
    diagnostico_paquete = 'Cero errores; no abre dispositivos'
    pruebas_fisicas_ampliadas = 'Pendientes'
    datos_locales_conservados = $conservadosKalixPrueba
}
$manifestKalixPrueba | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath (Join-Path $nuevoKalixPrueba 'COMPILACION_2026-10-11.json') -Encoding utf8
$null = New-Item -ItemType Directory -Path (Split-Path $respaldoKalixPrueba -Parent) -Force
Move-Item -LiteralPath $destinoKalixPrueba -Destination $respaldoKalixPrueba
try {
    Move-Item -LiteralPath $nuevoKalixPrueba -Destination $destinoKalixPrueba
} catch {
    Move-Item -LiteralPath $respaldoKalixPrueba -Destination $destinoKalixPrueba
    throw
}
$manifestKalixPrueba | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath $registroKalixPrueba -Encoding utf8
Write-Output 'EXE actualizado, datos conservados y distribución anterior respaldada.'
