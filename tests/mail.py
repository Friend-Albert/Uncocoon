import smtplib
from email.mime.text import MIMEText
 
mailserver = "smtp.163.com"
username_send = '18813058416@163.com'
password = 'STbSv32bFLuNp6NU'
username_recv = '18813058416@163.com'
mail = MIMEText('成功！')
mail['Subject'] = 'Python测试'
mail['From'] = username_send
mail['To'] = username_recv
smtp = smtplib.SMTP_SSL(mailserver)
smtp.login(username_send,password)
smtp.sendmail(username_send,username_recv,mail.as_string())
smtp.quit()
print ('success')