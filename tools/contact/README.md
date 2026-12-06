# Форма обращения (/contact/)

Страницу `site/contact/index.html` собирает `tools/build_pages.py`, обработчик `site/contact/send.php` копируется из `tools/contact/send.php`.
Деплой кладёт оба файла в `/var/www/genealogy/contact/`. Чтобы PHP исполнялся, на сервере один раз нужна настройка nginx
(в блоке `server` сайта genealogy.den-red.ru, до общего `location /`):

```nginx
location = /contact/send.php {
    include fastcgi_params;
    fastcgi_param SCRIPT_FILENAME /var/www/genealogy/contact/send.php;
    fastcgi_pass unix:/run/php/php8.5-fpm.sock;   # тот же php-fpm, что у webtrees (/base/)
    client_max_body_size 64k;
}
location ~ \.php$ { return 404; }   # другие .php в каталоге сайта не отдавать и не исполнять
```

Журнал: `/var/lib/genealogy-contact/requests.jsonl` (вне каталога сайта, одна строка JSON на обращение:
номер, время UTC и МСК, IP, браузер, тема, имя, почта, страница, текст, отправлено ли письмо, статус).
Каталог создаётся один раз: `install -d -m 750 -o www-data -g www-data /var/lib/genealogy-contact`.

Просмотр: `tail -n 20 /var/lib/genealogy-contact/requests.jsonl | jq .`
Копия на почту odp1987@mail.ru уходит, только если на сервере настроен `sendmail`; иначе `mail_sent: false`, обращение всё равно в журнале.
