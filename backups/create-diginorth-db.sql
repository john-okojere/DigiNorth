CREATE DATABASE IF NOT EXISTS diginorth_prod_db CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER IF NOT EXISTS 'diginorth_user'@'%' IDENTIFIED BY 'c2KBEtoNCwh0lm*YPxbTBI+EkTo[';
ALTER USER 'diginorth_user'@'%' IDENTIFIED BY 'c2KBEtoNCwh0lm*YPxbTBI+EkTo[';
GRANT ALL PRIVILEGES ON diginorth_prod_db.* TO 'diginorth_user'@'%';
FLUSH PRIVILEGES;
