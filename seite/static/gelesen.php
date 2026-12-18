<?php
// Gelesen-Haken des Lesesaals, für alle Geräte und Browser gemeinsam.
// GET liefert alle Haken als {"notiz": "Zeitpunkt"}. POST mit {"notiz": "...", "gelesen": true|false}
// setzt oder löscht einen und liefert danach alle. Gespeichert wird in lesehaken.json daneben;
// bauen.py lässt diese Datei beim Hochladen stehen und sichert sie nach DATEN/lesehaken.json.
header("Content-Type: application/json; charset=utf-8");
header("Cache-Control: no-store");
$datei = __DIR__ . "/lesehaken.json";
$hoechstens = 50000;

function lies($datei) {
    $daten = is_file($datei) ? json_decode((string) file_get_contents($datei), true) : [];
    return is_array($daten) ? $daten : [];
}

if ($_SERVER["REQUEST_METHOD"] === "GET") {
    echo json_encode((object) lies($datei), JSON_UNESCAPED_UNICODE);
    exit;
}
if ($_SERVER["REQUEST_METHOD"] !== "POST") {
    http_response_code(405);
    exit;
}
$eingabe = json_decode((string) file_get_contents("php://input", false, null, 0, 1000), true);
$notiz = is_array($eingabe) ? ($eingabe["notiz"] ?? "") : "";
if (!is_string($notiz) || !preg_match('/^[A-Za-z0-9][A-Za-z0-9_.-]{0,150}$/', $notiz)) {
    http_response_code(400);
    echo '{"fehler": "keine gültige Notiz"}';
    exit;
}
$sperre = fopen(__DIR__ . "/lesehaken.lock", "c");
flock($sperre, LOCK_EX);
$haken = lies($datei);
if (!empty($eingabe["gelesen"])) {
    if (!isset($haken[$notiz]) && count($haken) >= $hoechstens) {
        http_response_code(507);
        echo '{"fehler": "zu viele Haken"}';
        exit;
    }
    $haken[$notiz] = date("c");
} else {
    unset($haken[$notiz]);
}
$neu = $datei . ".tmp";
file_put_contents($neu, json_encode((object) $haken, JSON_UNESCAPED_UNICODE));
rename($neu, $datei);
flock($sperre, LOCK_UN);
echo json_encode((object) $haken, JSON_UNESCAPED_UNICODE);
