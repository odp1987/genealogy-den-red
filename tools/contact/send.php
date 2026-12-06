<?php
// Приём обращений с формы /contact/ (genealogy.den-red.ru).
// Каждое обращение пишется одной строкой JSON в журнал вне каталога сайта:
//   /var/lib/genealogy-contact/requests.jsonl  (права 0640, владелец — пользователь php-fpm)
// Отправка копии на почту — если на сервере работает mail(); результат тоже пишется в журнал.
// Подключение в nginx — tools/contact/README.md.
declare(strict_types=1);

const LOG_DIR = '/var/lib/genealogy-contact';
const LOG_FILE = LOG_DIR . '/requests.jsonl';
const MAIL_TO = 'odp1987@mail.ru';
const RATE_MAX = 5;          // не больше 5 обращений
const RATE_WINDOW = 3600;    // за час с одного адреса
const TOPICS = ['removal' => 'Скрыть или удалить сведения', 'law' => 'Нарушение законодательства РФ',
                'error' => 'Ошибка на сайте', 'relative' => 'Родственник, документы', 'other' => 'Другое'];

$wantsJson = str_contains($_SERVER['HTTP_ACCEPT'] ?? '', 'application/json');

function reply(bool $ok, string $id = '', string $error = ''): never {
    global $wantsJson;
    if ($wantsJson) {
        header('Content-Type: application/json; charset=utf-8');
        http_response_code($ok ? 200 : 400);
        echo json_encode($ok ? ['ok' => true, 'id' => $id] : ['ok' => false, 'error' => $error], JSON_UNESCAPED_UNICODE);
    } else {
        header('Location: /contact/?' . ($ok ? 'ok=' . rawurlencode($id) : 'err=1'), true, 303);
    }
    exit;
}

function field(string $k, int $max): string {
    $v = trim((string)($_POST[$k] ?? ''));
    $v = preg_replace('/[\x00-\x08\x0B\x0C\x0E-\x1F\x7F]/u', '', $v) ?? '';
    return mb_substr($v, 0, $max);
}

if (($_SERVER['REQUEST_METHOD'] ?? '') !== 'POST') { header('Location: /contact/', true, 303); exit; }

$ip = $_SERVER['HTTP_X_REAL_IP'] ?? $_SERVER['REMOTE_ADDR'] ?? '';
if (field('website', 200) !== '') reply(true, 'H' . date('ymdHis'));   // ловушка для ботов: делаем вид, что приняли

$topic = field('topic', 20);
$name = field('name', 200);
$email = field('email', 200);
$page = field('page', 500);
$message = field('message', 5000);
if (!isset(TOPICS[$topic])) $topic = 'other';
if ($name === '' || $message === '') reply(false, '', 'Заполните имя и сообщение.');
if (!filter_var($email, FILTER_VALIDATE_EMAIL)) reply(false, '', 'Проверьте адрес электронной почты.');
if (($_POST['consent'] ?? '') !== '1') reply(false, '', 'Нужно согласие на обработку данных обращения.');

if (!is_dir(LOG_DIR) && !@mkdir(LOG_DIR, 0750, true)) reply(false, '', 'Журнал обращений недоступен. Напишите на ' . MAIL_TO . '.');

// ограничение частоты по адресу (хранится хэш адреса)
$rl = LOG_DIR . '/rate-' . substr(hash('sha256', $ip), 0, 16);
$now = time();
$stamps = array_filter(array_map('intval', @file($rl, FILE_IGNORE_NEW_LINES) ?: []), fn($t) => $t > $now - RATE_WINDOW);
if (count($stamps) >= RATE_MAX) reply(false, '', 'Слишком много обращений за час. Попробуйте позже или напишите на ' . MAIL_TO . '.');
$stamps[] = $now;
@file_put_contents($rl, implode("\n", $stamps), LOCK_EX);

$id = date('Ymd-His') . '-' . bin2hex(random_bytes(2));
$rec = [
    'id' => $id,
    'time_utc' => gmdate('Y-m-d\TH:i:s\Z'),
    'time_msk' => (new DateTime('now', new DateTimeZone('Europe/Moscow')))->format('Y-m-d H:i:s'),
    'ip' => $ip,
    'user_agent' => mb_substr((string)($_SERVER['HTTP_USER_AGENT'] ?? ''), 0, 300),
    'referer' => mb_substr((string)($_SERVER['HTTP_REFERER'] ?? ''), 0, 500),
    'topic' => $topic,
    'topic_title' => TOPICS[$topic],
    'name' => $name,
    'email' => $email,
    'page' => $page,
    'message' => $message,
    'consent' => true,
    'status' => 'новое',
];

$subject = '=?UTF-8?B?' . base64_encode('Обращение с сайта genealogy.den-red.ru: ' . TOPICS[$topic] . ' (' . $id . ')') . '?=';
$body = "Номер: $id\nВремя (МСК): {$rec['time_msk']}\nТема: " . TOPICS[$topic] . "\nИмя: $name\nПочта: $email\nСтраница: $page\nIP: $ip\n\n$message\n";
$headers = "Content-Type: text/plain; charset=UTF-8\r\nFrom: genealogy.den-red.ru <noreply@den-red.ru>\r\nReply-To: $email";
$rec['mail_sent'] = function_exists('mail') ? @mail(MAIL_TO, $subject, $body, $headers) : false;

$line = json_encode($rec, JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES) . "\n";
if (@file_put_contents(LOG_FILE, $line, FILE_APPEND | LOCK_EX) === false) {
    reply(false, '', 'Не удалось сохранить обращение. Напишите на ' . MAIL_TO . '.');
}
@chmod(LOG_FILE, 0640);
reply(true, $id);
