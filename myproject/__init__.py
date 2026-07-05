import pymysql

# Bypass MariaDB version check + make PyMySQL act like mysqlclient
pymysql.version_info = (1, 4, 6, "final", 0)
pymysql.install_as_MySQLdb()