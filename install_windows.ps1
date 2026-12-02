#Requires -Version 5.1
<#
  Installe la surveillance des offres V.I.E sur ce PC Windows :
    1. environnement Python local (.venv) avec les dépendances ;
    2. fichier .env avec les identifiants e-mail (demandés une seule fois)
       et e-mail de test ;
    3. tâche planifiée « Surveillance VIE » : lancée 1 minute après
       l'ouverture de session, puis toutes les heures tant que le PC est allumé.

  Utilisation (ou double-clic sur install_windows.bat) :
    powershell -ExecutionPolicy Bypass -File .\install_windows.ps1
  Désinstallation :
    powershell -ExecutionPolicy Bypass -File .\install_windows.ps1 -Uninstall
#>
param([switch]$Uninstall)

$ErrorActionPreference = 'Stop'

$TaskName = 'Surveillance VIE'
$Root = $PSScriptRoot
$Script = Join-Path $Root 'check_offers.py'
$Requirements = Join-Path $Root 'requirements.txt'
$Venv = Join-Path $Root '.venv'
$VenvPython = Join-Path $Venv 'Scripts\python.exe'
$VenvPythonw = Join-Path $Venv 'Scripts\pythonw.exe'
$EnvFile = Join-Path $Root '.env'
$LogFile = Join-Path $Root 'check_offers.log'

function Write-Step([string]$Message) {
  Write-Host ''
  Write-Host "==> $Message" -ForegroundColor Cyan
}

# Lance un exécutable et échoue proprement si son code de retour n'est pas 0.
function Invoke-Checked([string]$Exe, [string[]]$Arguments, [string]$What) {
  $ErrorActionPreference = 'Continue'
  & $Exe @Arguments
  if ($LASTEXITCODE -ne 0) { throw "$What a échoué (code $LASTEXITCODE)." }
}

# Cherche un Python >= 3.8 : d'abord le lanceur « py », puis « python ».
# (Le « python.exe » du Microsoft Store qui ouvre juste le Store est ignoré.)
function Find-Python {
  $ErrorActionPreference = 'Continue'
  $candidates = @(
    @{ Exe = 'py'; Args = @('-3') },
    @{ Exe = 'python'; Args = @() }
  )
  foreach ($c in $candidates) {
    if (-not (Get-Command $c.Exe -ErrorAction SilentlyContinue)) { continue }
    $probe = $c.Args + @('-c', 'import sys; sys.exit(0 if sys.version_info >= (3, 8) else 1)')
    & $c.Exe @probe 2>$null | Out-Null
    if ($LASTEXITCODE -eq 0) { return $c }
  }
  return $null
}

if ($Uninstall) {
  if (Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue) {
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
    Write-Host "Tâche planifiée « $TaskName » supprimée."
  } else {
    Write-Host "Aucune tâche « $TaskName » à supprimer."
  }
  return
}

if (-not (Test-Path $Script)) { throw "check_offers.py introuvable dans $Root" }

# 1. Python + dépendances ------------------------------------------------------
Write-Step 'Préparation de Python'
if (-not (Test-Path $VenvPython)) {
  $py = Find-Python
  if (-not $py) {
    throw ('Python 3 introuvable. Installe-le depuis https://www.python.org/downloads/ ' +
           '(coche « Add python.exe to PATH »), puis relance ce script.')
  }
  Write-Host "Création de l'environnement Python dans $Venv"
  Invoke-Checked $py.Exe ($py.Args + @('-m', 'venv', $Venv)) 'La création du .venv'
}
Invoke-Checked $VenvPython @('-m', 'pip', 'install', '--disable-pip-version-check', '-q', '-r', $Requirements) "L'installation des dépendances"
Write-Host 'Dépendances installées.'

# 2. Identifiants e-mail -------------------------------------------------------
Write-Step 'Identifiants e-mail'
if (Test-Path $EnvFile) {
  Write-Host "$EnvFile existe déjà : identifiants conservés (supprime-le pour les ressaisir)."
} else {
  Write-Host 'Mêmes valeurs que les secrets GitHub SMTP_USER / SMTP_PASS / EMAIL_TO.'
  Write-Host "SMTP_PASS est un mot de passe d'application Gmail (16 lettres), pas ton mot de passe Gmail :"
  Write-Host 'https://myaccount.google.com/apppasswords'
  do { $smtpUser = (Read-Host "Adresse Gmail d'envoi (SMTP_USER)").Trim() } while (-not $smtpUser)
  do {
    $secure = Read-Host "Mot de passe d'application (SMTP_PASS)" -AsSecureString
    $smtpPass = [System.Net.NetworkCredential]::new('', $secure).Password
  } while (-not $smtpPass)
  # Gmail affiche le mot de passe d'application par groupes de 4 : on retire les espaces.
  if (($smtpPass -replace ' ', '') -match '^[A-Za-z]{16}$') { $smtpPass = $smtpPass -replace ' ', '' }
  $emailTo = (Read-Host "Adresse qui reçoit les alertes (EMAIL_TO) [Entrée = $smtpUser]").Trim()
  if (-not $emailTo) { $emailTo = $smtpUser }

  $lines = @("SMTP_USER=$smtpUser", "SMTP_PASS=$smtpPass", "EMAIL_TO=$emailTo")
  [System.IO.File]::WriteAllLines($EnvFile, $lines, (New-Object System.Text.UTF8Encoding($false)))
  Write-Host "Identifiants enregistrés dans $EnvFile"
}

Write-Step "Envoi d'un e-mail de test"
& $VenvPython $Script --test-email
switch ($LASTEXITCODE) {
  0 { }
  2 {
    Remove-Item $EnvFile
    throw ("Gmail a refusé l'adresse ou le mot de passe d'application (identifiants effacés). " +
           'Relance le script pour les ressaisir.')
  }
  3 {
    throw ("Les serveurs Gmail sont injoignables depuis ce PC (identifiants conservés dans .env). " +
           "Cause la plus fréquente : la protection e-mail d'un antivirus (Avast, AVG, ESET, Kaspersky...) " +
           "ou un réseau qui bloque l'envoi de mails. Voir « Dépannage » dans le README.")
  }
  default { throw "L'e-mail de test n'est pas parti (voir l'erreur ci-dessus)." }
}

# 3. Tâche planifiée -----------------------------------------------------------
Write-Step "Création de la tâche planifiée « $TaskName »"
$user = [System.Security.Principal.WindowsIdentity]::GetCurrent().Name
function Esc([string]$s) { [System.Security.SecurityElement]::Escape($s) }

# Déclencheur : ouverture de session (+1 min pour laisser le réseau se connecter),
# puis répétition toutes les heures sans limite de durée.
# StartWhenAvailable : rattrape une exécution manquée (PC en veille).
$taskXml = @"
<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo>
    <Description>Surveillance des nouvelles offres V.I.E (check_offers.py) : au démarrage de la session puis toutes les heures.</Description>
  </RegistrationInfo>
  <Triggers>
    <LogonTrigger>
      <Repetition>
        <Interval>PT1H</Interval>
        <StopAtDurationEnd>false</StopAtDurationEnd>
      </Repetition>
      <Enabled>true</Enabled>
      <UserId>$(Esc $user)</UserId>
      <Delay>PT1M</Delay>
    </LogonTrigger>
  </Triggers>
  <Principals>
    <Principal id="Author">
      <UserId>$(Esc $user)</UserId>
      <LogonType>InteractiveToken</LogonType>
      <RunLevel>LeastPrivilege</RunLevel>
    </Principal>
  </Principals>
  <Settings>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <AllowHardTerminate>true</AllowHardTerminate>
    <StartWhenAvailable>true</StartWhenAvailable>
    <RunOnlyIfNetworkAvailable>false</RunOnlyIfNetworkAvailable>
    <AllowStartOnDemand>true</AllowStartOnDemand>
    <Enabled>true</Enabled>
    <Hidden>false</Hidden>
    <RunOnlyIfIdle>false</RunOnlyIfIdle>
    <WakeToRun>false</WakeToRun>
    <ExecutionTimeLimit>PT15M</ExecutionTimeLimit>
    <Priority>7</Priority>
  </Settings>
  <Actions Context="Author">
    <Exec>
      <Command>$(Esc $VenvPythonw)</Command>
      <Arguments>$(Esc ('"' + $Script + '"'))</Arguments>
      <WorkingDirectory>$(Esc $Root)</WorkingDirectory>
    </Exec>
  </Actions>
</Task>
"@

Register-ScheduledTask -TaskName $TaskName -Xml $taskXml -Force | Out-Null
Write-Host "Tâche créée pour $user."

# 4. Premier lancement ---------------------------------------------------------
Write-Step 'Premier lancement de la vérification'
Start-ScheduledTask -TaskName $TaskName
$deadline = (Get-Date).AddMinutes(4)
# 267009 = en cours d'exécution, 267011 = pas encore lancée.
do {
  Start-Sleep -Seconds 2
  $state = (Get-ScheduledTask -TaskName $TaskName).State
  $result = (Get-ScheduledTaskInfo -TaskName $TaskName).LastTaskResult
  $busy = ($state -in 'Running', 'Queued') -or ($result -in 267009, 267011)
} while ($busy -and (Get-Date) -lt $deadline)

if (Test-Path $LogFile) {
  Write-Host 'Dernières lignes du journal :'
  Get-Content $LogFile -Tail 8 -Encoding UTF8 | ForEach-Object { Write-Host "  $_" }
}
if ($busy) {
  Write-Host 'La vérification tourne encore (réseau lent ?) : consulte le journal dans quelques minutes.' -ForegroundColor Yellow
} elseif ($result -eq 0) {
  Write-Host ''
  Write-Host "Installation terminée. La surveillance se lancera à chaque ouverture de session, puis toutes les heures." -ForegroundColor Green
  Write-Host "Journal : $LogFile"
} else {
  Write-Host ''
  Write-Host "La tâche est installée mais la première vérification a échoué (code $result). Regarde le journal : $LogFile" -ForegroundColor Yellow
}
