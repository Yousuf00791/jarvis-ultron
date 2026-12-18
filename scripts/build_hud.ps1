# Build HUD assets from the researched open-source stack:
# Style Dictionary (tokens) + Tailwind CSS + daisyUI + three.js + GSAP.
$ErrorActionPreference = 'Stop'
Set-Location (Split-Path (Split-Path $MyInvocation.MyCommand.Path -Parent) -Parent)

New-Item -ItemType Directory -Force -Path ..\src\jarvis_ultron\static | Out-Null

Write-Host 'Building design tokens...'
npx style-dictionary build --config web\style-dictionary.config.mjs

Write-Host 'Compiling Tailwind + daisyUI CSS...'
npx @tailwindcss/cli -i web\input.css -o src\jarvis_ultron\static\app.css --minify

Write-Host 'Copying JS libraries and HUD module...'
Copy-Item node_modules\three\build\three.module.js src\jarvis_ultron\static\three.module.js -Force
Copy-Item node_modules\three\build\three.core.js src\jarvis_ultron\static\three.core.js -Force
Copy-Item node_modules\gsap\dist\gsap.min.js src\jarvis_ultron\static\gsap.min.js -Force
Copy-Item web\hud.js src\jarvis_ultron\static\hud.js -Force

Write-Host 'Vendoring Paper Shaders and three.js postprocessing...'
if (Test-Path src\jarvis_ultron\static\paper) { Remove-Item src\jarvis_ultron\static\paper -Recurse -Force }
Copy-Item node_modules\@paper-design\shaders\dist src\jarvis_ultron\static\paper -Recurse -Force
if (Test-Path src\jarvis_ultron\static\three-addons) { Remove-Item src\jarvis_ultron\static\three-addons -Recurse -Force }
New-Item -ItemType Directory -Force -Path src\jarvis_ultron\static\three-addons | Out-Null
Copy-Item node_modules\three\examples\jsm\postprocessing src\jarvis_ultron\static\three-addons\postprocessing -Recurse -Force
Copy-Item node_modules\three\examples\jsm\shaders src\jarvis_ultron\static\three-addons\shaders -Recurse -Force

Write-Host 'HUD assets built in src/jarvis_ultron/static/'
