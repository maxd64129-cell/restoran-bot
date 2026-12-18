# -*- coding: utf-8 -*-
import os

# Render'da bular Environment Variables orqali beriladi
BOT_TOKEN = os.getenv("vk1.a.tV6HtoCOtVyo5wsUWju06yd9PNGIaPAMHdoyUA0s1lj_wjmRRXVkGNsZuqvibmS876gdx8gqTm-8UU6HV-miARnhvvQdn77nf40MZeleecP9SnjXhGU1vbYfGHL93HsD7_ziTn95jBg1kp7xYaoJWZnob_RID8Fw1C09UbbKkCrNsat3PxNWesskvcFU9w7hRyPh_IQo7awpM5nXGmhBpw", "")
GROUP_ID = int(os.getenv("244230077", "0") or 0)
ADMIN_ID = int(os.getenv("871161680", "0") or 0)
KITCHEN_ID = int(os.getenv("KITCHEN_ID", str(871161680)) or 871161680)

# UptimeRobot ping serveri porti (Render o'zi PORT ni beradi, default 8080)
PORT = int(os.getenv("PORT", "8080") or 8080)

# Eski koddagi nomlar bilan mosligi uchun
VK_TOKEN = BOT_TOKEN
