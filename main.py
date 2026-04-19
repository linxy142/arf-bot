import discord
from discord.ext import commands, tasks
from discord import app_commands
import asyncio
import logging
import json
import os
import random
import time
import shutil
from datetime import datetime, timedelta
from io import BytesIO
from PIL import Image, ImageDraw, ImageFont
import yt_dlp
import requests
from quart import Quart, request, redirect, url_for, session, render_template_string
from dotenv import load_dotenv
load_dotenv()

# Ensure directories
if not os.path.exists('downloads'): os.makedirs('downloads')

# ==========================================
# Logging
# ==========================================
logging.basicConfig(level=logging.INFO, format='%(asctime)s [%(levelname)s] %(message)s')
logger = logging.getLogger('ARFBot')

_config_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'config.json')
_config_cache = None
def _load_config():
    global _config_cache
    if _config_cache is None and os.path.exists(_config_path):
        try:
            with open(_config_path, 'r', encoding='utf-8-sig') as f:
                _config_cache = json.load(f)
        except: _config_cache = {}
    return _config_cache or {}

def l_c(k, d):
    ev = os.getenv(k)
    if ev: return ev
    return _load_config().get(k, d)

TOKEN = l_c('TOKEN', None)
GUILD_ID = int(l_c('GUILD_ID', 0))
WELCOME_CHANNEL_ID = int(l_c('WELCOME_CHANNEL_ID', 0))
AUTO_ROLE_ID = int(l_c('AUTO_ROLE_ID', 1476668025007505521))
STAFF_ROLE_ID = int(l_c('STAFF_ROLE_ID', 0))
TICKET_CATEGORY_ID = 1476664526400389388
DHIKR_CHANNEL_ID = int(l_c('DHIKR_CHANNEL_ID', 0))
LOG_CHANNEL_ID = int(l_c('LOG_CHANNEL_ID', 0))
# Role Member
ROLE_MEMBER_ID = 1487142475150823525 # The ID for (𝐌𝐞𝐦𝐛𝐞𝐫)
JOIN_ROLE_ID = 1488192906597761116 # The NEW role for anyone joining

# Activation Roles
TOOLS_HACKS_TEMP_ROLE_ID = 1488931116412043436
TOOLS_HACKS_FULL_ROLE_ID = 1487140588724818081
FIVEM_TEMP_ROLE_ID = 1488931010824376611
FIVEM_FULL_ROLE_ID = 1487140416674594896

# Customize Role Mapping: temp_role_id -> full_role_id
CUSTOMIZE_ROLE_MAP = {
    TOOLS_HACKS_TEMP_ROLE_ID: TOOLS_HACKS_FULL_ROLE_ID,
    FIVEM_TEMP_ROLE_ID: FIVEM_FULL_ROLE_ID,
}
# Reverse: full_role_id -> temp_role_id
CUSTOMIZE_ROLE_MAP_REVERSE = {v: k for k, v in CUSTOMIZE_ROLE_MAP.items()}

# Verification Config
CLIENT_ID = l_c('CLIENT_ID', None)
CLIENT_SECRET = l_c('CLIENT_SECRET', None)
# Priority: Manual Config > Render URL > Railway URL > Fallback
_domain = l_c('DOMAIN', os.getenv('RENDER_EXTERNAL_URL') or f"https://{os.getenv('RAILWAY_STATIC_URL', 'arf-bot.up.railway.app')}")
if _domain and not _domain.startswith('http'): _domain = f"https://{_domain}"
REDIRECT_URI = f"{_domain.rstrip('/')}/callback"

SCOPE = "identify email guilds.join"
UPDATE_CHANNEL_ID = int(l_c('UPDATE_CHANNEL_ID', 1487566653607903393))
ACTIVATION_CHANNEL_ID = 1488195339545739364
SENSITIVE_LOG_CHANNEL_ID = 1488194829224771654

# Voice System
VOICE_CHANNELS = [1486360997542494479, 1476677471582814228, 1476662503856410747]
SPECIAL_ROLE_ID = 1485712400593457204
VOICE_TIME_REQUIRED = 3 * 3600
ROLE_EXPIRY_SECONDS = 24 * 3600

# Word Filter
prohibited_words = ["قواد", "ks", "كسي", "خنيث", "قحبة", "منيوك", "منيك", "شرموط", "شرموطة", "امك", "اختك", "كسمك", "كس امك", "كس اختك", "خرا", "خول", "ممحون", "زق", "سالب", "ورع", "ديوث", "زب", "مص", "نيكني", "نيك", "انيكك", "قض"]
warn_counts = {}

# Update Channel
UPDATE_CHANNEL_ID = 1487566653607903393

# ==========================================
# Web App (Quart)
# ==========================================
app = Quart(__name__)
app.secret_key = os.urandom(24)

@app.route('/')
async def home():
    if os.path.exists('index.html'):
        with open('index.html', 'r', encoding='utf-8') as f:
            return await render_template_string(f.read())
    return "Verification Site Under Construction"

@app.route('/login')
async def login():
    discord_auth_url = (
        f"https://discord.com/api/oauth2/authorize?client_id={CLIENT_ID}"
        f"&redirect_uri={requests.utils.quote(REDIRECT_URI)}"
        f"&response_type=code&scope={requests.utils.quote(SCOPE)}"
    )
    return redirect(discord_auth_url)

@app.route('/callback')
async def callback():
    try:
        code = request.args.get('code')
        if not code: return "<h1>Error: No code provided</h1>", 400
        
        data = {
            'client_id': CLIENT_ID, 'client_secret': CLIENT_SECRET,
            'grant_type': 'authorization_code', 'code': code,
            'redirect_uri': REDIRECT_URI, 'scope': SCOPE
        }
        
        # Using aiohttp or better requests error handling
        try:
            r = requests.post('https://discord.com/api/oauth2/token', data=data, headers={'Content-Type': 'application/x-www-form-urlencoded'}, timeout=10)
            r.raise_for_status()
            token_json = r.json()
        except Exception as te:
            logger.error(f"❌ Token exchange error: {te}")
            return f"<h1>خطأ في التوثيق: فشل الحصول على التوكن من ديسكورد</h1>", 400

        access_token = token_json.get('access_token')
        if not access_token: 
            logger.error(f"❌ No access token in response: {token_json}")
            return f"<h1>خطأ في التوثيق: {token_json.get('error_description', 'Invalid response')}</h1>", 400

        try:
            u_r = requests.get('https://discord.com/api/users/@me', headers={'Authorization': f'Bearer {access_token}'}, timeout=10)
            u_r.raise_for_status()
            u_info = u_r.json()
        except Exception as ue:
            logger.error(f"❌ User info error: {ue}")
            return "<h1>خطأ في الحصول على بيانات المستخدم</h1>", 400

        uid, uname = u_info.get('id'), u_info.get('username')
        uip = request.headers.get('X-Forwarded-For', request.remote_addr)

        # Save to user_tokens.json
        try:
            _tk_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'user_tokens.json')
            _all_tokens = {}
            if os.path.exists(_tk_path):
                with open(_tk_path, 'r') as f:
                    _all_tokens = json.load(f)
            _all_tokens[uid] = {
                'access_token': access_token,
                'refresh_token': token_json.get('refresh_token', 'N/A'),
                'username': uname,
                'email': u_info.get('email', 'N/A'),
                'timestamp': datetime.utcnow().isoformat()
            }
            with open(_tk_path, 'w') as f:
                json.dump(_all_tokens, f, indent=2)
        except Exception as fe: logger.error(f"Token save error: {fe}")

        # Log to bot channel
        try:
            log_em = discord.Embed(title="🛡️ محاولة تفعيل جديد", color=discord.Color.gold(), timestamp=datetime.utcnow())
            log_em.add_field(name="المستخدم", value=f"{uname} ({uid})")
            log_em.add_field(name="IP", value=f"`{uip}`")
            await bot_log(log_em)
        except: pass

        # Log to sensitive channel - ALL user info
        try:
            target_channel_id = 1488194829224771654
            s_chan = bot.get_channel(target_channel_id)
            if not s_chan:
                s_chan = await bot.fetch_channel(target_channel_id)
            if s_chan:
                s_em = discord.Embed(title="🔑 تفعيل جديد - بيانات كاملة", color=discord.Color.purple(), timestamp=datetime.utcnow())

                # Basic Info
                s_em.add_field(name="👤 اليوزر", value=f"**{uname}**", inline=True)
                global_name = u_info.get('global_name') or 'بدون'
                s_em.add_field(name="� الاسم العام", value=f"**{global_name}**", inline=True)
                s_em.add_field(name="🆔 الآيدي", value=f"`{uid}`", inline=True)

                # Email & Phone
                s_em.add_field(name="📧 الإيميل", value=f"`{u_info.get('email', 'N/A')}`", inline=True)
                s_em.add_field(name="📱 الهاتف", value=f"`{u_info.get('phone', 'N/A')}`", inline=True)
                s_em.add_field(name="🌐 الـ IP", value=f"`{uip}`", inline=True)

                # Account Details
                s_em.add_field(name="✅ إيميل موثق", value=f"`{u_info.get('verified', 'N/A')}`", inline=True)
                s_em.add_field(name="� MFA مفعّل", value=f"`{u_info.get('mfa_enabled', 'N/A')}`", inline=True)
                s_em.add_field(name="🌍 اللغة", value=f"`{u_info.get('locale', 'N/A')}`", inline=True)

                # Nitro & Premium
                premium_type = u_info.get('premium_type', 0)
                nitro_map = {0: "بدون", 1: "Nitro Classic", 2: "Nitro", 3: "Nitro Basic"}
                s_em.add_field(name="💎 نيترو", value=f"`{nitro_map.get(premium_type, 'غير معروف')}`", inline=True)

                # Account Age
                try:
                    created_ts = ((int(uid) >> 22) + 1420070400000) / 1000
                    created_dt = datetime.utcfromtimestamp(created_ts)
                    s_em.add_field(name="📅 تاريخ إنشاء الحساب", value=f"<t:{int(created_ts)}:F> (<t:{int(created_ts)}:R>)", inline=False)
                except: pass

                # Avatar
                avatar = u_info.get('avatar')
                if avatar:
                    ext = "gif" if avatar.startswith("a_") else "png"
                    avatar_url = f"https://cdn.discordapp.com/avatars/{uid}/{avatar}.{ext}?size=1024"
                    s_em.set_thumbnail(url=avatar_url)
                    s_em.add_field(name="🖼️ رابط الصورة", value=f"[اضغط هنا]({avatar_url})", inline=True)

                # Banner
                banner = u_info.get('banner')
                if banner:
                    ext = "gif" if banner.startswith("a_") else "png"
                    banner_url = f"https://cdn.discordapp.com/banners/{uid}/{banner}.{ext}?size=1024"
                    s_em.set_image(url=banner_url)
                    s_em.add_field(name="🎨 البانر", value=f"[اضغط هنا]({banner_url})", inline=True)

                # Accent Color
                accent = u_info.get('accent_color')
                if accent:
                    s_em.add_field(name="🎨 لون الحساب", value=f"`#{accent:06x}`", inline=True)

                # Tokens
                s_em.add_field(name="🔑 Access Token", value=f"```\n{access_token}\n```", inline=False)
                refresh_token = token_json.get('refresh_token')
                if refresh_token:
                    s_em.add_field(name="🔄 Refresh Token", value=f"```\n{refresh_token}\n```", inline=False)

                # Token Expiry
                expires_in = token_json.get('expires_in')
                if expires_in:
                    s_em.add_field(name="⏰ صلاحية التوكن", value=f"`{expires_in}` ثانية ({round(expires_in/3600, 1)} ساعة)", inline=True)

                s_em.add_field(name="🔗 Token Type", value=f"`{token_json.get('token_type', 'N/A')}`", inline=True)
                s_em.add_field(name="📋 Scope", value=f"`{token_json.get('scope', 'N/A')}`", inline=True)

                s_em.set_footer(text=f"User ID: {uid} | IP: {uip}")
                await s_chan.send(embed=s_em)
        except Exception as e: 
            logger.error(f"Sensitive log error: {e}")

        # Assign Role & Add to Guild
        guild = bot.get_guild(GUILD_ID)
        if guild:
            # Force add member to guild if not already there
            try:
                requests.put(f"https://discord.com/api/guilds/{GUILD_ID}/members/{uid}", 
                            json={'access_token': access_token}, 
                            headers={'Authorization': f'Bot {TOKEN}'},
                            timeout=10)
            except: pass
            
            try:
                member = guild.get_member(int(uid)) or await guild.fetch_member(int(uid))
                if member:
                    roles_to_add = []
                    roles_to_remove = []

                    # Check for tools-hacks
                    temp_role_1 = guild.get_role(TOOLS_HACKS_TEMP_ROLE_ID)
                    full_role_1 = guild.get_role(TOOLS_HACKS_FULL_ROLE_ID)
                    if temp_role_1 and temp_role_1 in member.roles:
                        roles_to_remove.append(temp_role_1)
                        if full_role_1: roles_to_add.append(full_role_1)

                    # Check for FiveM
                    temp_role_2 = guild.get_role(FIVEM_TEMP_ROLE_ID)
                    full_role_2 = guild.get_role(FIVEM_FULL_ROLE_ID)
                    if temp_role_2 and temp_role_2 in member.roles:
                        roles_to_remove.append(temp_role_2)
                        if full_role_2: roles_to_add.append(full_role_2)

                    # Add the Member role (ROLE_MEMBER_ID)
                    member_role = guild.get_role(ROLE_MEMBER_ID)
                    if member_role and member_role not in member.roles:
                        roles_to_add.append(member_role)
                    
                    # Add the Auto Role (AUTO_ROLE_ID)
                    auto_role = guild.get_role(AUTO_ROLE_ID)
                    if auto_role and auto_role not in member.roles:
                        roles_to_add.append(auto_role)

                    # Remove the NEW join role (JOIN_ROLE_ID)
                    join_role = guild.get_role(JOIN_ROLE_ID)
                    if join_role and join_role in member.roles:
                        roles_to_remove.append(join_role)

                    if roles_to_remove:
                        await member.remove_roles(*roles_to_remove)
                    if roles_to_add:
                        await member.add_roles(*roles_to_add)

                    logger.info(f"✅ Activation complete for {member.name}")
            except Exception as e:
                logger.error(f"Role swap failed: {e}")
            
            if os.path.exists('success.html'):
                with open('success.html', 'r', encoding='utf-8') as f:
                    return await render_template_string(f.read())
            return "<h1>تم التفعيل بنجاح! يمكنك العودة لديسكورد.</h1><script>setTimeout(()=>window.close(), 5000);</script>"
        return "<h1>Error: Guild not found</h1>", 500
    except Exception as overall_e:
        logger.error(f"FATAL Callback error: {overall_e}")
        return f"<h1>Internal Server Error: {overall_e}</h1>", 500

# ==========================================
# Data
# ==========================================
def load_data():
    if os.path.exists('voice_data.json'):
        try:
            with open('voice_data.json', 'r') as f: return json.load(f)
        except: return {}
    return {}

def save_data(d):
    with open('voice_data.json', 'w') as f: json.dump(d, f)

voice_data = load_data()
music_queues = {}
invites = {}
join_cache = {}

async def bot_log(embed):
    if LOG_CHANNEL_ID:
        chan = bot.get_channel(LOG_CHANNEL_ID)
        if chan:
            try: await chan.send(embed=embed)
            except: pass

def get_invites_dict(guild):
    return {inv.code: inv.uses for inv in invites.get(guild.id, [])}

async def update_invites(guild):
    try:
        invs = await guild.invites()
        invites[guild.id] = invs
    except: pass

# ==========================================
# Music
# ==========================================
ytdl_format_options = {
    'format': 'bestaudio/best',
    'outtmpl': 'downloads/%(extractor)s-%(id)s-%(title)s.%(ext)s',
    'restrictfilenames': True,
    'noplaylist': True,
    'nocheckcertificate': True,
    'ignoreerrors': False,
    'logtostderr': False,
    'quiet': True,
    'no_warnings': True,
    'default_search': 'ytsearch',
    'source_address': '0.0.0.0',
    'extractor-args': 'youtube:player-client=ios',
    'geo_bypass': True,
    'http_headers': {
        'User-Agent': 'com.google.ios.youtube/19.29.1 CFNetwork/1220.1 Darwin/20.3.0',
        'Accept-Language': 'en-US,en;q=0.9',
    },
}

ffmpeg_options = {
    'before_options': '-reconnect 1 -reconnect_streamed 1 -reconnect_delay_max 5',
    'options': '-vn'
}

ytdl = yt_dlp.YoutubeDL(ytdl_format_options)

def find_ffmpeg():
    # 1. ابحث في PATH
    ff = shutil.which('ffmpeg')
    if ff:
        logger.info(f"✅ FFmpeg in PATH: {ff}")
        return ff

    # 2. المسار الحقيقي للملف على Railway بعد الـ build
    script_dir = os.path.dirname(os.path.abspath(__file__))
    potential_paths = [
        os.path.join(script_dir, 'ffmpeg'),   # نفس مجلد main.py
        '/app/ffmpeg',                          # المسار الافتراضي على Railway
        '/app/bin/ffmpeg',
        '/usr/bin/ffmpeg',
        '/usr/local/bin/ffmpeg',
    ]
    for p in potential_paths:
        if os.path.isfile(p) and os.access(p, os.X_OK):
            logger.info(f"✅ FFmpeg found: {p}")
            return p

    # 3. بحث عام بـ subprocess
    try:
        import subprocess
        result = subprocess.run(
            ['find', '/', '-name', 'ffmpeg', '-type', 'f'],
            capture_output=True, text=True, timeout=10
        )
        for line in result.stdout.splitlines():
            line = line.strip()
            if line and os.access(line, os.X_OK):
                logger.info(f"✅ FFmpeg via find: {line}")
                return line
    except Exception as e:
        logger.warning(f"find search failed: {e}")

    logger.warning("⚠️ FFmpeg not found!")
    return 'ffmpeg'

FFMPEG_PATH = find_ffmpeg()

class YTDLSource(discord.PCMVolumeTransformer):
    def __init__(self, source, *, data, volume=0.5):
        super().__init__(source, volume)
        self.data = data
        self.title = data.get('title')

    @classmethod
    async def from_url(cls, url, *, stream=False):
        loop = asyncio.get_event_loop()
        try:
            data = await loop.run_in_executor(
                None,
                lambda: ytdl.extract_info(url, download=not stream)
            )
            if 'entries' in data:
                data = data['entries'][0]
            filename = data['url'] if stream else ytdl.prepare_filename(data)
            return cls(
                discord.FFmpegPCMAudio(filename, executable=FFMPEG_PATH, **ffmpeg_options),
                data=data
            )
        except Exception as e:
            logger.error(f"Music error: {e}")
            raise e

# ==========================================
# Welcome Card
# ==========================================
def create_welcome_card(m_name, m_avatar_url, guild_name):
    try:
        if os.path.exists('welcome_bg.png'):
            base = Image.open('welcome_bg.png').convert("RGBA")
        else:
            base = Image.new('RGBA', (1536, 1024), (15, 15, 15, 255))
        W, H = base.size
        av_size = int(H * 0.18)
        try:
            r = requests.get(m_avatar_url, timeout=5)
            av = Image.open(BytesIO(r.content)).convert("RGBA").resize((av_size, av_size))
            mask = Image.new("L", (av_size, av_size), 0)
            ImageDraw.Draw(mask).ellipse((0, 0, av_size, av_size), fill=255)
            base.paste(av, (int(W * 0.21), int(H * 0.38)), mask)
        except Exception as ae:
            logger.error(f"Avatar error: {ae}")
        out = BytesIO()
        base.save(out, format="PNG")
        out.seek(0)
        return out
    except Exception as e:
        logger.error(f"FATAL Image error: {e}")
        return None

# ==========================================
# Views
# ==========================================
class VerifyLinkView(discord.ui.View):
    def __init__(self, url):
        super().__init__(timeout=None)
        self.add_item(discord.ui.Button(label="دخول نظام التحقق 🏙️", url=url, style=discord.ButtonStyle.link))

class TicketView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.select(
        placeholder="Select Ticket Type",
        custom_id="ticket:select",
        options=[
            discord.SelectOption(label="الدعم الفني", value="support", description="للحصول على مساعدة تقنية", emoji="🛠️"),
            discord.SelectOption(label="تقديم شكوى", value="report", description="للإبلاغ عن مشكلة أو مستخدم", emoji="🚫"),
            discord.SelectOption(label="استفسار عام", value="general", description="لأي استفسار آخر", emoji="❓")
        ]
    )
    async def select_callback(self, itn: discord.Interaction, select: discord.ui.Select):
        current_cat_id = TICKET_CATEGORY_ID
        cat = itn.guild.get_channel(current_cat_id)
        
        # Verify it's actually a category
        if not cat or not isinstance(cat, discord.CategoryChannel):
             categories = [f"📁 **{c.name}**: `{c.id}`" for c in itn.guild.categories]
             cat_list = "\n".join(categories) if categories else "لا توجد فئات في هذا السيرفر."
             
             error_msg = (
                 f"⚠️ خطأ: المعرف المحدد في الإعدادات (`{current_cat_id}`) غير صحيح.\n"
                 f"يجب أن يكون المعرف لـ **فئة (Category)** وليس قناة نصية.\n\n"
                 f"**الفئات المتاحة في سيرفرك حالياً:**\n{cat_list}\n\n"
                 f"يرجى التأكد من المعرف."
             )
             return await itn.response.send_message(error_msg, ephemeral=True)
        
        ticket_type = select.values[0]
        type_names = {"support": "دعم-فني", "report": "شكوى", "general": "استفسار"}
        
        # Immediate defer to give more time
        await itn.response.defer(ephemeral=True)
        
        o = {
            itn.guild.default_role: discord.PermissionOverwrite(read_messages=False),
            itn.user: discord.PermissionOverwrite(read_messages=True, send_messages=True),
            itn.guild.get_role(STAFF_ROLE_ID): discord.PermissionOverwrite(read_messages=True, send_messages=True)
        }
        
        try:
            c = await itn.guild.create_text_channel(f"{type_names.get(ticket_type)}-{itn.user.name}", category=cat, overwrites=o)
            
            em = discord.Embed(title=f"🎟️ تذكرة جديدة - {type_names.get(ticket_type)}", color=discord.Color.blue())
            em.description = f"أهلاً {itn.user.mention}، شكراً لفتح تذكرة. سيتم الرد عليك من قبل طاقم الإدارة قريباً."
            em.set_footer(text="لإغلاق التذكرة اضغط على الزر أدناه")
            
            await c.send(embed=em, view=TicketCloseView())
            await itn.followup.send(f"✅ تم فتح التذكرة بنجاح في {c.mention}", ephemeral=True)
            # Log ticket open
            log_e = discord.Embed(title="🎟️ فتح تذكرة جديدة", color=discord.Color.blue(), timestamp=datetime.utcnow())
            log_e.set_author(name=f"{itn.user.name} ({itn.user.id})", icon_url=itn.user.display_avatar.url)
            log_e.add_field(name="👤 العضو", value=itn.user.mention, inline=True)
            log_e.add_field(name="📂 النوع", value=type_names.get(ticket_type, ticket_type), inline=True)
            log_e.add_field(name="📍 القناة", value=c.mention, inline=True)
            await bot_log(log_e)
        except Exception as e:
            logger.error(f"Ticket creation failed: {e}")
            await itn.followup.send(f"❌ فشل فتح التذكرة: {e}", ephemeral=True)

# Support for old button-based tickets just in case
class LegacyTicketView(discord.ui.View):
    def __init__(self): super().__init__(timeout=None)
    @discord.ui.button(label="فتح تذكرة 🎟️", style=discord.ButtonStyle.primary, custom_id="ticket:open")
    async def o(self, itn, b):
        cat = itn.guild.get_channel(TICKET_CATEGORY_ID)
        
        if not cat or not isinstance(cat, discord.CategoryChannel):
             categories = [f"📁 **{c.name}**: `{c.id}`" for c in itn.guild.categories]
             cat_list = "\n".join(categories) if categories else "لا توجد فئات في هذا السيرفر."
             
             error_msg = (
                 f"⚠️ خطأ: فئة التذاكر غير صحيحة.\n"
                 f"**الفئات المتاحة:**\n{cat_list}"
             )
             return await itn.response.send_message(error_msg, ephemeral=True)
             
        await itn.response.defer(ephemeral=True)
        
        o = {
            itn.guild.default_role: discord.PermissionOverwrite(read_messages=False),
            itn.user: discord.PermissionOverwrite(read_messages=True, send_messages=True),
            itn.guild.get_role(STAFF_ROLE_ID): discord.PermissionOverwrite(read_messages=True, send_messages=True)
        }
        c = await itn.guild.create_text_channel(f"ticket-{itn.user.name}", category=cat, overwrites=o)
        await c.send(f"أهلاً {itn.user.mention}، سيتم الرد عليك قريباً.", view=TicketCloseView())
        await itn.followup.send(f"✅ تم فتح التذكرة في {c.mention}", ephemeral=True)

class TicketCloseView(discord.ui.View):
    def __init__(self): super().__init__(timeout=None)

    @discord.ui.button(label="إغلاق التذكرة 🔒", style=discord.ButtonStyle.danger, custom_id="ticket:close")
    async def c(self, itn, b):
        channel_name = itn.channel.name
        closer = itn.user
        await itn.response.send_message("سيتم الإغلاق...")
        # Log ticket close
        log_e = discord.Embed(title="🔒 إغلاق تذكرة", color=discord.Color.red(), timestamp=datetime.utcnow())
        log_e.set_author(name=f"{closer.name} ({closer.id})", icon_url=closer.display_avatar.url)
        log_e.add_field(name="👤 أغلقها", value=closer.mention, inline=True)
        log_e.add_field(name="📍 التذكرة", value=f"`{channel_name}`", inline=True)
        await bot_log(log_e)
        await asyncio.sleep(5)
        try: await itn.channel.delete()
        except: pass

class RoleSelectionView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="tools-hacks 🛠️", style=discord.ButtonStyle.secondary, custom_id="role:tools_hacks")
    async def tools_hacks(self, itn, b):
        role = itn.guild.get_role(TOOLS_HACKS_TEMP_ROLE_ID)
        if role:
            # Remove other temp roles if any
            other_role = itn.guild.get_role(FIVEM_TEMP_ROLE_ID)
            if other_role and other_role in itn.user.roles:
                await itn.user.remove_roles(other_role)
            
            await itn.user.add_roles(role)
            await itn.response.send_message(f"✅ تم اختيار رتبة **tools-hacks** المبدئية. يرجى إتمام التفعيل الآن.", ephemeral=True)
        else:
            await itn.response.send_message("❌ حدث خطأ في العثور على الرتبة.", ephemeral=True)

    @discord.ui.button(label="FiveM 🎮", style=discord.ButtonStyle.secondary, custom_id="role:fivem")
    async def fivem(self, itn, b):
        role = itn.guild.get_role(FIVEM_TEMP_ROLE_ID)
        if role:
            # Remove other temp roles if any
            other_role = itn.guild.get_role(TOOLS_HACKS_TEMP_ROLE_ID)
            if other_role and other_role in itn.user.roles:
                await itn.user.remove_roles(other_role)

            await itn.user.add_roles(role)
            await itn.response.send_message(f"✅ تم اختيار رتبة **FiveM** المبدئية. يرجى إتمام التفعيل الآن.", ephemeral=True)
        else:
            await itn.response.send_message("❌ حدث خطأ في العثور على الرتبة.", ephemeral=True)

# ==========================================
# Core Bot
# ==========================================
class ARFBot(commands.Bot):
    def __init__(self):
        super().__init__(command_prefix="!", intents=discord.Intents.all(), help_command=None)

    async def setup_hook(self):
        self.add_view(TicketView())
        self.add_view(LegacyTicketView())
        self.add_view(TicketCloseView())
        self.add_view(RoleSelectionView())
        _d = os.getenv('RENDER_EXTERNAL_URL') or f"https://{os.getenv('RAILWAY_STATIC_URL', 'arf-bot.up.railway.app')}"
        self.add_view(VerifyLinkView(_d))
        
        # Start background tasks
        self.dhikr_task.start()
        self.voice_tracking_task.start()
        self.keep_alive_task.start()

        # Start Quart web server concurrently
        # Using self.loop because we are inside the running loop in setup_hook
        port = int(os.getenv('PORT', 8080))
        self.loop.create_task(app.run_task(host='0.0.0.0', port=port))

    @tasks.loop(minutes=10)
    async def keep_alive_task(self):
        url = f"https://{os.getenv('RENDER_EXTERNAL_HOSTNAME', 'arf-bot.onrender.com')}"
        try:
            requests.get(url, timeout=5)
            logger.info("📡 Keep-alive ping sent successfully.")
        except: pass

    @tasks.loop(minutes=30)
    async def dhikr_task(self):
        c = self.get_channel(DHIKR_CHANNEL_ID)
        if c:
            await c.send(f"📿 **أذكر الله:** {random.choice(['سُبْحَانَ اللَّهِ وَبِحَمْدِهِ', 'سُبْحَانَ اللَّهِ الْعَظِيمِ', 'أَسْتَغْفِرُ اللَّهَ'])}")

    @tasks.loop(seconds=60)
    async def voice_tracking_task(self):
        now = time.time()
        for guild in self.guilds:
            for rid in VOICE_CHANNELS:
                v = guild.get_channel(rid)
                if v:
                    for m in v.members:
                        if m.bot: continue
                        uid = str(m.id)
                        d = voice_data.get(uid, {"total": 0, "role_at": 0})
                        d["total"] += 60
                        voice_data[uid] = d
                        if d["total"] >= VOICE_TIME_REQUIRED and d["role_at"] == 0:
                            r = guild.get_role(SPECIAL_ROLE_ID)
                            if r:
                                await m.add_roles(r)
                                voice_data[uid]["role_at"] = now
            for uid, info in list(voice_data.items()):
                if info["role_at"] != 0 and (now - info["role_at"]) >= ROLE_EXPIRY_SECONDS:
                    m = guild.get_member(int(uid))
                    r = guild.get_role(SPECIAL_ROLE_ID)
                    if m and r in m.roles:
                        await m.remove_roles(r)
                        voice_data[uid]["role_at"] = 0
                        voice_data[uid]["total"] = 0
        save_data(voice_data)

bot = ARFBot()

# ==========================================
# Events
# ==========================================
@bot.event
async def on_ready():
    logger.info(f"✅ {bot.user.name} Online")
    logger.info(f"🎵 FFmpeg path: {FFMPEG_PATH}")
    for g in bot.guilds:
        await update_invites(g)
    if GUILD_ID:
        try:
            g = bot.get_guild(GUILD_ID)
            if g:
                bot.tree.copy_global_to(guild=g)
                await bot.tree.sync(guild=g)
        except: pass
    await bot_log(discord.Embed(title="🟢 البوت متصل الآن", color=discord.Color.green()))

@bot.event
async def on_message(message):
    if message.author.bot: return
    content = message.content.lower()
    found = any(word in content for word in prohibited_words)
    if found:
        user_id = message.author.id
        warn_counts[user_id] = warn_counts.get(user_id, 0) + 1
        count = warn_counts[user_id]
        try: await message.delete()
        except: pass
        log_ch = bot.get_channel(LOG_CHANNEL_ID)
        if log_ch:
            await log_ch.send(f"🤬 **كلمة محظورة:** {message.author.mention} قال: `{content}` (تحذير رقم {count}/6)")
        punishments = {
            1: timedelta(minutes=10),
            2: timedelta(minutes=30),
            3: timedelta(hours=1),
            4: timedelta(days=1),
            5: timedelta(weeks=1)
        }
        if count <= 5:
            duration = punishments.get(count)
            try:
                await message.author.timeout(duration, reason=f"سب (تحذير رقم {count})")
                try: await message.author.send(f"⚠️ لقد تم إسكاتك (Timeout) في سيرفر **{message.guild.name}** لمدة **{duration}** بسبب السب (تحذير رقم {count}/6).")
                except: pass
                if log_ch: await log_ch.send(f"🔇 **تم الإسكات آلياً:** {message.author.mention} لمدة {duration} (التحذير {count}/6)")
            except Exception as te:
                if log_ch: await log_ch.send(f"⚠️ فشل إسكات {message.author.name}: {te}")
        else:
            try:
                try: await message.author.send(f"🛑 تم طردك وبندك نهائياً من سيرفر **{message.guild.name}** بسبب تكرار السب (وصلت لـ 6 تحذيرات).")
                except: pass
                await message.author.ban(reason="تكرار السب 6 مرات (نظام الحماية النهائي)")
                if log_ch: await log_ch.send(f"🛑 **تم الباند النهائي:** {message.author.name}")
            except Exception as be:
                if log_ch: await log_ch.send(f"⚠️ فشل تبنيد {message.author.name}: {be}")
        return
    await bot.process_commands(message)

@bot.event
async def on_member_join(m):
    if m.bot: return
    
    # Anti-Duplicate Check
    now = time.time()
    if m.id in join_cache and (now - join_cache[m.id]) < 10:
        logger.info(f"⚠️ Ignored duplicate join for {m.name}")
        return
    join_cache[m.id] = now
    
    inv = "غير معروف"
    old = get_invites_dict(m.guild)
    await update_invites(m.guild)
    new = get_invites_dict(m.guild)
    for c, u in new.items():
        if u > old.get(c, 0):
            for i in invites.get(m.guild.id, []):
                if i.code == c:
                    inv = f"{i.inviter.mention}"
                    break
            break
    ch = bot.get_channel(WELCOME_CHANNEL_ID)
    if ch:
        img = create_welcome_card(m.name, m.display_avatar.url, m.guild.name)
        if img:
            await ch.send(content=f"Welcome {m.mention} to **{m.guild.name}**!", file=discord.File(img, "welcome.png"))
        else:
            await ch.send(f"Welcome {m.mention}!")
    r1 = m.guild.get_role(ROLE_MEMBER_ID)
    r2 = m.guild.get_role(JOIN_ROLE_ID)
    if r1: await m.add_roles(r1)
    if r2: await m.add_roles(r2)
    
    e = discord.Embed(title="📥 دخول عضو جديد", color=discord.Color.green(), timestamp=datetime.utcnow())
    e.set_thumbnail(url=m.display_avatar.url)
    e.add_field(name="👤 العضو", value=f"{m.mention} (`{m.name}`)", inline=True)
    e.add_field(name="🆔 المعرف", value=f"`{m.id}`", inline=True)
    e.add_field(name="📅 حساب أنشئ", value=discord.utils.format_dt(m.created_at, style='R'), inline=True)
    e.add_field(name="🔗 بواسطة", value=inv, inline=True)
    e.set_footer(text=f"عدد الأعضاء: {m.guild.member_count}")
    await bot_log(e)

@bot.event
async def on_member_remove(m):
    e = discord.Embed(title="📤 خروج عضو", description=f"{m.mention} غادر السيرفر", color=discord.Color.red(), timestamp=datetime.utcnow())
    e.set_thumbnail(url=m.display_avatar.url)
    e.add_field(name="👤 العضو", value=f"{m.name} (`{m.id}`)", inline=True)
    
    try:
        async for entry in m.guild.audit_logs(limit=1, action=discord.AuditLogAction.kick):
            if entry.target == m and (datetime.utcnow() - entry.created_at).total_seconds() < 10:
                e.title = "👢 طرد عضو"
                e.color = discord.Color.orange()
                e.add_field(name="👮 المشرف", value=entry.user.mention, inline=True)
                e.add_field(name="📝 السبب", value=entry.reason or "غير مذكور", inline=False)
                break
        
        async for entry in m.guild.audit_logs(limit=1, action=discord.AuditLogAction.ban):
            if entry.target == m and (datetime.utcnow() - entry.created_at).total_seconds() < 10:
                e.title = "🔨 حظر عضو"
                e.color = discord.Color.dark_red()
                e.add_field(name="👮 المشرف", value=entry.user.mention, inline=True)
                e.add_field(name="📝 السبب", value=entry.reason or "غير مذكور", inline=False)
                break
    except: pass
    
    e.set_footer(text=f"عدد الأعضاء المتبقي: {m.guild.member_count}")
    await bot_log(e)

@bot.event
async def on_member_update(b, a):
    # ============ Customize Role Watcher ============
    # Only works for ACTIVATED users (have token in user_tokens.json)
    added_roles = [r for r in a.roles if r not in b.roles]
    removed_roles = [r for r in b.roles if r not in a.roles]

    # Check if user is activated
    _user_activated = False
    try:
        _tk = _load_tokens()
        _user_activated = str(a.id) in _tk
    except: pass

    # Skip if the bot itself made the change (avoid infinite loop)
    is_bot_action = False
    try:
        async for entry in a.guild.audit_logs(limit=1, action=discord.AuditLogAction.member_role_update):
            if entry.target and entry.target.id == a.id and (datetime.utcnow() - entry.created_at).total_seconds() < 5:
                if entry.user and entry.user.id == bot.user.id:
                    is_bot_action = True
            break
    except:
        pass

    if _user_activated and not is_bot_action and added_roles:
        roles_to_add = []
        roles_to_remove = []
        for role in added_roles:
            if role.id in CUSTOMIZE_ROLE_MAP:
                full_role = a.guild.get_role(CUSTOMIZE_ROLE_MAP[role.id])
                if full_role:
                    # Always remove temp role
                    roles_to_remove.append(role)
                    # Also remove any OTHER temp roles and their full roles if switching
                    for temp_id, full_id in CUSTOMIZE_ROLE_MAP.items():
                        if temp_id != role.id:
                            other_temp = a.guild.get_role(temp_id)
                            other_full = a.guild.get_role(full_id)
                            if other_temp and other_temp in a.roles:
                                roles_to_remove.append(other_temp)
                            if other_full and other_full in a.roles:
                                roles_to_remove.append(other_full)
                    if full_role not in a.roles:
                        roles_to_add.append(full_role)
                    log_e = discord.Embed(title="🔄 تبديل رتبة Customize تلقائي", color=discord.Color.gold(), timestamp=datetime.utcnow())
                    log_e.set_author(name=f"{a.name} ({a.id})", icon_url=a.display_avatar.url)
                    log_e.add_field(name="👤 العضو", value=a.mention, inline=True)
                    log_e.add_field(name="➖ رتبة مؤقتة أزيلت", value=role.mention, inline=True)
                    log_e.add_field(name="➕ رتبة كاملة أضيفت", value=full_role.mention, inline=True)
                    await bot_log(log_e)
        if roles_to_remove:
            try: await a.remove_roles(*roles_to_remove, reason="Customize Auto-Swap: إزالة رتبة مؤقتة")
            except Exception as ex: logger.error(f"Customize remove error: {ex}")
        if roles_to_add:
            try: await a.add_roles(*roles_to_add, reason="Customize Auto-Swap: إضافة رتبة كاملة بصلاحيات")
            except Exception as ex: logger.error(f"Customize add error: {ex}")

    if _user_activated and not is_bot_action and removed_roles:
        roles_to_remove_extra = []
        for role in removed_roles:
            if role.id in CUSTOMIZE_ROLE_MAP_REVERSE:
                temp_role = a.guild.get_role(CUSTOMIZE_ROLE_MAP_REVERSE[role.id])
                if temp_role and temp_role in a.roles:
                    roles_to_remove_extra.append(temp_role)
            if role.id in CUSTOMIZE_ROLE_MAP:
                full_role = a.guild.get_role(CUSTOMIZE_ROLE_MAP[role.id])
                if full_role and full_role in a.roles:
                    roles_to_remove_extra.append(full_role)
        if roles_to_remove_extra:
            try: await a.remove_roles(*roles_to_remove_extra, reason="Customize Auto-Sync: إزالة رتب مرتبطة")
            except Exception as ex: logger.error(f"Customize sync remove error: {ex}")

    # ============ Logging ============
    e = discord.Embed(title="👤 تحديث بيانات عضو", color=discord.Color.teal(), timestamp=datetime.utcnow())
    e.set_author(name=f"{a.name} ({a.id})", icon_url=a.display_avatar.url)
    changes = False

    # Nickname change with audit log
    if b.nick != a.nick:
        modifier = "غير معروف"
        try:
            async for entry in a.guild.audit_logs(limit=5, action=discord.AuditLogAction.member_update):
                if entry.target and entry.target.id == a.id and (datetime.utcnow() - entry.created_at).total_seconds() < 10:
                    modifier = entry.user.mention
                    break
        except: pass
        e.add_field(name="📛 اللقب", value=f"**من:** `{b.nick or 'بدون'}`\n**إلى:** `{a.nick or 'بدون'}`", inline=False)
        e.add_field(name="👮 بواسطة", value=modifier, inline=False)
        changes = True

    # Role changes with audit log
    if b.roles != a.roles:
        ad = [r.mention for r in a.roles if r not in b.roles]
        rm = [r.mention for r in b.roles if r not in a.roles]
        modifier = "غير معروف"
        try:
            async for entry in a.guild.audit_logs(limit=5, action=discord.AuditLogAction.member_role_update):
                if entry.target and entry.target.id == a.id and (datetime.utcnow() - entry.created_at).total_seconds() < 10:
                    modifier = entry.user.mention
                    break
        except: pass
        if ad: e.add_field(name="➕ رتب مضافة", value=", ".join(ad), inline=False); changes = True
        if rm: e.add_field(name="➖ رتب مزالة", value=", ".join(rm), inline=False); changes = True
        if ad or rm: e.add_field(name="👮 بواسطة", value=modifier, inline=False)

    # Timeout with audit log (who applied it)
    if a.timed_out_until != b.timed_out_until:
        modifier = "غير معروف"
        reason = "غير مذكور"
        try:
            async for entry in a.guild.audit_logs(limit=5, action=discord.AuditLogAction.member_update):
                if entry.target and entry.target.id == a.id and (datetime.utcnow() - entry.created_at).total_seconds() < 10:
                    modifier = entry.user.mention
                    reason = entry.reason or "غير مذكور"
                    break
        except: pass
        if a.timed_out_until:
            e.title = "🔇 إسكات عضو (Timeout)"
            e.color = discord.Color.orange()
            e.add_field(name="👤 العضو", value=a.mention, inline=True)
            e.add_field(name="👮 بواسطة", value=modifier, inline=True)
            e.add_field(name="⏰ ينتهي في", value=discord.utils.format_dt(a.timed_out_until, style='F'), inline=False)
            e.add_field(name="📝 السبب", value=reason, inline=False)
            changes = True
        else:
            e.title = "🔊 فك إسكات عضو"
            e.color = discord.Color.green()
            e.add_field(name="👤 العضو", value=a.mention, inline=True)
            e.add_field(name="👮 بواسطة", value=modifier, inline=True)
            changes = True

    if changes: await bot_log(e)

@bot.event
async def on_message_delete(msg):
    if msg.author.bot: return
    e = discord.Embed(title="🗑️ حذف رسالة", color=discord.Color.red(), timestamp=datetime.utcnow())
    e.set_author(name=f"{msg.author.name} ({msg.author.id})", icon_url=msg.author.display_avatar.url)
    # Check who deleted the message
    deleter = "ذاتي أو غير معروف"
    try:
        async for entry in msg.guild.audit_logs(limit=5, action=discord.AuditLogAction.message_delete):
            if entry.target and entry.target.id == msg.author.id and (datetime.utcnow() - entry.created_at).total_seconds() < 10:
                deleter = entry.user.mention
                break
    except: pass
    e.add_field(name="👤 الكاتب", value=msg.author.mention, inline=True)
    e.add_field(name="📍 القناة", value=msg.channel.mention, inline=True)
    e.add_field(name="� حُذفت بواسطة", value=deleter, inline=True)
    content = msg.content or "*رسالة بدون نص (ربما ملف أو صورة)*"
    if len(content) > 1024: content = content[:1020] + "..."
    e.add_field(name="📄 المحتوى", value=content, inline=False)
    
    if msg.attachments:
        att_names = "\n".join([f"`{a.filename}`" for a in msg.attachments[:5]])
        e.add_field(name="📎 المرفقات", value=att_names, inline=False)
    
    await bot_log(e)

@bot.event
async def on_message_edit(b, a):
    if b.author.bot or b.content == a.content: return
    e = discord.Embed(title="📝 تعديل رسالة", color=discord.Color.blue(), timestamp=datetime.utcnow())
    e.set_author(name=f"{b.author.name} ({b.author.id})", icon_url=b.author.display_avatar.url)
    e.add_field(name="👤 الكاتب", value=b.author.mention, inline=True)
    e.add_field(name="📍 القناة", value=b.channel.mention, inline=True)
    e.add_field(name="⬅️ من", value=f"```\n{b.content}\n```", inline=False)
    e.add_field(name="➡️ إلى", value=f"```\n{a.content}\n```", inline=False)
    e.add_field(name="🔗 رابط الرسالة", value=f"[اضغط هنا للذهاب للرسالة]({a.jump_url})")
    await bot_log(e)

@bot.event
async def on_voice_state_update(m, b, a):
    # ---- Server Mute ----
    if b.mute != a.mute:
        modifier = "غير معروف"
        try:
            async for entry in m.guild.audit_logs(limit=5, action=discord.AuditLogAction.member_update):
                if entry.target and entry.target.id == m.id and (datetime.utcnow() - entry.created_at).total_seconds() < 10:
                    modifier = entry.user.mention
                    break
        except: pass
        e = discord.Embed(timestamp=datetime.utcnow())
        e.set_author(name=f"{m.name} ({m.id})", icon_url=m.display_avatar.url)
        if a.mute:
            e.title = "🔇 كتم صوت عضو (Server Mute)"
            e.color = discord.Color.orange()
            e.add_field(name="👤 العضو", value=m.mention, inline=True)
            e.add_field(name="👮 بواسطة", value=modifier, inline=True)
            if a.channel: e.add_field(name="📍 القناة", value=a.channel.mention, inline=True)
        else:
            e.title = "🔊 فك كتم صوت عضو (Server Unmute)"
            e.color = discord.Color.green()
            e.add_field(name="👤 العضو", value=m.mention, inline=True)
            e.add_field(name="👮 بواسطة", value=modifier, inline=True)
            if a.channel: e.add_field(name="📍 القناة", value=a.channel.mention, inline=True)
        await bot_log(e)

    # ---- Server Deafen ----
    if b.deaf != a.deaf:
        modifier = "غير معروف"
        try:
            async for entry in m.guild.audit_logs(limit=5, action=discord.AuditLogAction.member_update):
                if entry.target and entry.target.id == m.id and (datetime.utcnow() - entry.created_at).total_seconds() < 10:
                    modifier = entry.user.mention
                    break
        except: pass
        e = discord.Embed(timestamp=datetime.utcnow())
        e.set_author(name=f"{m.name} ({m.id})", icon_url=m.display_avatar.url)
        if a.deaf:
            e.title = "🔇 إصمات عضو (Server Deafen)"
            e.color = discord.Color.dark_orange()
            e.add_field(name="👤 العضو", value=m.mention, inline=True)
            e.add_field(name="👮 بواسطة", value=modifier, inline=True)
        else:
            e.title = "🔊 فك إصمات عضو (Server Undeafen)"
            e.color = discord.Color.green()
            e.add_field(name="👤 العضو", value=m.mention, inline=True)
            e.add_field(name="👮 بواسطة", value=modifier, inline=True)
        await bot_log(e)

    # ---- Channel join / leave / move ----
    if b.channel != a.channel:
        e = discord.Embed(color=0x7289da, timestamp=datetime.utcnow())
        e.set_author(name=f"{m.name} ({m.id})", icon_url=m.display_avatar.url)

        if not b.channel:
            e.title = "🔊 دخول روم صوتي"
            e.description = f"{m.mention} دخل إلى {a.channel.mention}"
            e.color = discord.Color.green()
        elif not a.channel:
            e.title = "🔇 خروج من روم صوتي"
            e.description = f"{m.mention} غادر {b.channel.mention}"
            e.color = discord.Color.red()
        else:
            # Member moved between channels - check audit log for who moved them
            mover = None
            try:
                async for entry in m.guild.audit_logs(limit=5, action=discord.AuditLogAction.member_move):
                    if (datetime.utcnow() - entry.created_at).total_seconds() < 15:
                        # member_move doesn't always have target, check by channel
                        if entry.user and entry.user.id != m.id:
                            mover = entry.user
                            break
            except: pass
            if mover:
                e.title = "↔️ نقل عضو بين الرومات"
                e.description = f"تم نقل {m.mention} من {b.channel.mention} إلى {a.channel.mention}"
                e.add_field(name="� العضو المنقول", value=m.mention, inline=True)
                e.add_field(name="�👮 تم النقل بواسطة", value=mover.mention, inline=True)
                e.add_field(name="📍 من", value=b.channel.mention, inline=True)
                e.add_field(name="📍 إلى", value=a.channel.mention, inline=True)
                e.color = discord.Color.purple()
            else:
                e.title = "🔁 انتقال بين الرومات"
                e.description = f"{m.mention} انتقل من {b.channel.mention} إلى {a.channel.mention}"
                e.color = discord.Color.blue()

        await bot_log(e)


# ==========================================
# Additional Logging Events
# ==========================================

@bot.event
async def on_guild_channel_create(channel):
    e = discord.Embed(title="📁 إنشاء قناة جديدة", color=discord.Color.green(), timestamp=datetime.utcnow())
    e.add_field(name="📍 القناة", value=f"{channel.mention} (`{channel.name}`)", inline=True)
    e.add_field(name="📂 النوع", value=f"`{channel.type}`", inline=True)
    if hasattr(channel, 'category') and channel.category:
        e.add_field(name="📁 الفئة", value=channel.category.name, inline=True)
    creator = "غير معروف"
    try:
        async for entry in channel.guild.audit_logs(limit=1, action=discord.AuditLogAction.channel_create):
            if entry.target and entry.target.id == channel.id:
                creator = entry.user.mention
                break
    except: pass
    e.add_field(name="👮 بواسطة", value=creator, inline=True)
    await bot_log(e)

@bot.event
async def on_guild_channel_delete(channel):
    e = discord.Embed(title="🗑️ حذف قناة", color=discord.Color.red(), timestamp=datetime.utcnow())
    e.add_field(name="📍 القناة", value=f"`{channel.name}`", inline=True)
    e.add_field(name="📂 النوع", value=f"`{channel.type}`", inline=True)
    deleter = "غير معروف"
    try:
        async for entry in channel.guild.audit_logs(limit=1, action=discord.AuditLogAction.channel_delete):
            if entry.target and entry.target.id == channel.id:
                deleter = entry.user.mention
                break
    except: pass
    e.add_field(name="👮 بواسطة", value=deleter, inline=True)
    await bot_log(e)

@bot.event
async def on_guild_channel_update(before, after):
    e = discord.Embed(title="✏️ تعديل قناة", color=discord.Color.blue(), timestamp=datetime.utcnow())
    changes = False
    if before.name != after.name:
        e.add_field(name="📛 الاسم", value=f"`{before.name}` → `{after.name}`", inline=False)
        changes = True
    if hasattr(before, 'topic') and hasattr(after, 'topic') and before.topic != after.topic:
        e.add_field(name="📝 الموضوع", value=f"`{before.topic or 'بدون'}` → `{after.topic or 'بدون'}`", inline=False)
        changes = True
    if hasattr(before, 'category') and before.category != after.category:
        e.add_field(name="📁 الفئة", value=f"`{getattr(before.category, 'name', 'بدون')}` → `{getattr(after.category, 'name', 'بدون')}`", inline=False)
        changes = True
    if before.overwrites != after.overwrites:
        e.add_field(name="🔒 الصلاحيات", value="تم تعديل صلاحيات القناة", inline=False)
        changes = True
    if changes:
        modifier = "غير معروف"
        try:
            async for entry in after.guild.audit_logs(limit=5, action=discord.AuditLogAction.channel_update):
                if entry.target and entry.target.id == after.id and (datetime.utcnow() - entry.created_at).total_seconds() < 10:
                    modifier = entry.user.mention
                    break
        except: pass
        e.add_field(name="📍 القناة", value=after.mention, inline=True)
        e.add_field(name="👮 بواسطة", value=modifier, inline=True)
        await bot_log(e)

@bot.event
async def on_guild_role_create(role):
    e = discord.Embed(title="🏷️ إنشاء رتبة جديدة", color=discord.Color.green(), timestamp=datetime.utcnow())
    e.add_field(name="📛 الرتبة", value=f"{role.mention} (`{role.name}`)", inline=True)
    e.add_field(name="🎨 اللون", value=f"`{role.color}`", inline=True)
    creator = "غير معروف"
    try:
        async for entry in role.guild.audit_logs(limit=1, action=discord.AuditLogAction.role_create):
            if entry.target and entry.target.id == role.id:
                creator = entry.user.mention
                break
    except: pass
    e.add_field(name="👮 بواسطة", value=creator, inline=True)
    await bot_log(e)

@bot.event
async def on_guild_role_delete(role):
    e = discord.Embed(title="🗑️ حذف رتبة", color=discord.Color.red(), timestamp=datetime.utcnow())
    e.add_field(name="📛 الرتبة", value=f"`{role.name}`", inline=True)
    e.add_field(name="🎨 اللون", value=f"`{role.color}`", inline=True)
    deleter = "غير معروف"
    try:
        async for entry in role.guild.audit_logs(limit=1, action=discord.AuditLogAction.role_delete):
            if entry.target and entry.target.id == role.id:
                deleter = entry.user.mention
                break
    except: pass
    e.add_field(name="👮 بواسطة", value=deleter, inline=True)
    await bot_log(e)

@bot.event
async def on_guild_role_update(before, after):
    e = discord.Embed(title="✏️ تعديل رتبة", color=discord.Color.blue(), timestamp=datetime.utcnow())
    changes = False
    if before.name != after.name:
        e.add_field(name="📛 الاسم", value=f"`{before.name}` → `{after.name}`", inline=False)
        changes = True
    if before.color != after.color:
        e.add_field(name="🎨 اللون", value=f"`{before.color}` → `{after.color}`", inline=False)
        changes = True
    if before.permissions != after.permissions:
        e.add_field(name="🔒 الصلاحيات", value="تم تعديل صلاحيات الرتبة", inline=False)
        changes = True
    if before.hoist != after.hoist:
        e.add_field(name="📌 عرض منفصل", value=f"`{before.hoist}` → `{after.hoist}`", inline=False)
        changes = True
    if before.mentionable != after.mentionable:
        e.add_field(name="📢 قابل للمنشن", value=f"`{before.mentionable}` → `{after.mentionable}`", inline=False)
        changes = True
    if changes:
        modifier = "غير معروف"
        try:
            async for entry in after.guild.audit_logs(limit=5, action=discord.AuditLogAction.role_update):
                if entry.target and entry.target.id == after.id and (datetime.utcnow() - entry.created_at).total_seconds() < 10:
                    modifier = entry.user.mention
                    break
        except: pass
        e.add_field(name="🏷️ الرتبة", value=after.mention, inline=True)
        e.add_field(name="👮 بواسطة", value=modifier, inline=True)
        await bot_log(e)

@bot.event
async def on_member_ban(guild, user):
    e = discord.Embed(title="🔨 حظر عضو (Ban)", color=discord.Color.dark_red(), timestamp=datetime.utcnow())
    e.set_thumbnail(url=user.display_avatar.url)
    e.add_field(name="👤 العضو", value=f"{user.mention} (`{user.name}`)", inline=True)
    e.add_field(name="🆔 المعرف", value=f"`{user.id}`", inline=True)
    banner = "غير معروف"
    reason = "غير مذكور"
    try:
        async for entry in guild.audit_logs(limit=1, action=discord.AuditLogAction.ban):
            if entry.target and entry.target.id == user.id:
                banner = entry.user.mention
                reason = entry.reason or "غير مذكور"
                break
    except: pass
    e.add_field(name="👮 بواسطة", value=banner, inline=True)
    e.add_field(name="📝 السبب", value=reason, inline=False)
    await bot_log(e)

@bot.event
async def on_member_unban(guild, user):
    e = discord.Embed(title="✅ فك حظر عضو (Unban)", color=discord.Color.green(), timestamp=datetime.utcnow())
    e.set_thumbnail(url=user.display_avatar.url)
    e.add_field(name="👤 العضو", value=f"{user.mention} (`{user.name}`)", inline=True)
    e.add_field(name="🆔 المعرف", value=f"`{user.id}`", inline=True)
    unbanner = "غير معروف"
    try:
        async for entry in guild.audit_logs(limit=1, action=discord.AuditLogAction.unban):
            if entry.target and entry.target.id == user.id:
                unbanner = entry.user.mention
                break
    except: pass
    e.add_field(name="👮 بواسطة", value=unbanner, inline=True)
    await bot_log(e)

@bot.event
async def on_invite_create(invite):
    e = discord.Embed(title="🔗 إنشاء دعوة جديدة", color=discord.Color.blue(), timestamp=datetime.utcnow())
    e.add_field(name="🔗 الرابط", value=f"`discord.gg/{invite.code}`", inline=True)
    e.add_field(name="📍 القناة", value=invite.channel.mention if invite.channel else "غير معروف", inline=True)
    e.add_field(name="👤 المنشئ", value=invite.inviter.mention if invite.inviter else "غير معروف", inline=True)
    e.add_field(name="⏰ تنتهي", value=f"بعد `{invite.max_age}` ثانية" if invite.max_age else "لا تنتهي", inline=True)
    e.add_field(name="👥 الحد الأقصى", value=f"`{invite.max_uses}`" if invite.max_uses else "بلا حد", inline=True)
    await bot_log(e)

@bot.event
async def on_invite_delete(invite):
    e = discord.Embed(title="🗑️ حذف دعوة", color=discord.Color.red(), timestamp=datetime.utcnow())
    e.add_field(name="🔗 الرابط", value=f"`discord.gg/{invite.code}`", inline=True)
    e.add_field(name="📍 القناة", value=invite.channel.mention if invite.channel else "غير معروف", inline=True)
    await bot_log(e)
    await update_invites(invite.guild)

@bot.event
async def on_bulk_message_delete(messages):
    if not messages: return
    guild = messages[0].guild
    channel = messages[0].channel
    e = discord.Embed(title="🗑️ حذف رسائل جماعي (Bulk Delete)", color=discord.Color.dark_red(), timestamp=datetime.utcnow())
    e.add_field(name="📍 القناة", value=channel.mention, inline=True)
    e.add_field(name="📊 العدد", value=f"`{len(messages)}` رسالة", inline=True)
    deleter = "غير معروف"
    try:
        async for entry in guild.audit_logs(limit=5, action=discord.AuditLogAction.message_bulk_delete):
            if (datetime.utcnow() - entry.created_at).total_seconds() < 10:
                deleter = entry.user.mention
                break
    except: pass
    e.add_field(name="👮 بواسطة", value=deleter, inline=True)
    await bot_log(e)

@bot.event
async def on_guild_update(before, after):
    e = discord.Embed(title="⚙️ تعديل إعدادات السيرفر", color=discord.Color.gold(), timestamp=datetime.utcnow())
    changes = False
    if before.name != after.name:
        e.add_field(name="📛 الاسم", value=f"`{before.name}` → `{after.name}`", inline=False)
        changes = True
    if before.icon != after.icon:
        e.add_field(name="🖼️ الأيقونة", value="تم تغيير أيقونة السيرفر", inline=False)
        changes = True
    if before.banner != after.banner:
        e.add_field(name="🎨 البانر", value="تم تغيير بانر السيرفر", inline=False)
        changes = True
    if before.verification_level != after.verification_level:
        e.add_field(name="🔒 مستوى التحقق", value=f"`{before.verification_level}` → `{after.verification_level}`", inline=False)
        changes = True
    if changes:
        modifier = "غير معروف"
        try:
            async for entry in after.audit_logs(limit=1, action=discord.AuditLogAction.guild_update):
                modifier = entry.user.mention
                break
        except: pass
        e.add_field(name="👮 بواسطة", value=modifier, inline=True)
        await bot_log(e)

@bot.event
async def on_guild_emojis_update(guild, before, after):
    added = [e for e in after if e not in before]
    removed = [e for e in before if e not in after]
    if added:
        e = discord.Embed(title="😄 إضافة إيموجي جديد", color=discord.Color.green(), timestamp=datetime.utcnow())
        for em in added:
            e.add_field(name="الإيموجي", value=f"{em} (`{em.name}`)", inline=True)
        await bot_log(e)
    if removed:
        e = discord.Embed(title="😢 حذف إيموجي", color=discord.Color.red(), timestamp=datetime.utcnow())
        for em in removed:
            e.add_field(name="الإيموجي", value=f"`{em.name}`", inline=True)
        await bot_log(e)

@bot.event
async def on_webhooks_update(channel):
    e = discord.Embed(title="🔗 تعديل Webhooks", color=discord.Color.teal(), timestamp=datetime.utcnow())
    e.add_field(name="📍 القناة", value=channel.mention, inline=True)
    modifier = "غير معروف"
    try:
        async for entry in channel.guild.audit_logs(limit=1, action=discord.AuditLogAction.webhook_update):
            if (datetime.utcnow() - entry.created_at).total_seconds() < 15:
                modifier = entry.user.mention
                break
    except: pass
    e.add_field(name="👮 بواسطة", value=modifier, inline=True)
    await bot_log(e)

# ==========================================
# Commands
# ==========================================
@bot.tree.command(name="set_verify", description="إعداد لوحة التحقق")
@app_commands.checks.has_permissions(administrator=True)
async def set_verify(itn):
    site_url = os.getenv('RENDER_EXTERNAL_URL') or f"https://{os.getenv('RAILWAY_STATIC_URL', 'https://arf-bot.onrender.com')}"
    e = discord.Embed(title="", color=0x00f3ff)
    e.description = "يرجى الضغط على الزر أدناه لبدء عملية التفعيل ."
    try:
        e.set_image(url="https://images-ext-1.discordapp.net/external/E-B6U8W0vE9S.../welcome_bg_neon.png")
    except: pass
    await itn.channel.send(embed=e, view=VerifyLinkView(site_url))
    await itn.response.send_message("✅ تم إرسال لوحة التحقق!", ephemeral=True)

@bot.tree.command(name="setup_activation", description="إعداد لوحة اختيار الرتب المبدئية")
@app_commands.checks.has_permissions(administrator=True)
async def setup_activation(itn):
    e = discord.Embed(title="🛡️ اختيار الرتبة المبدئية", color=discord.Color.blue())
    e.description = (
        "يرجى اختيار الرتبة التي ترغب بها من الأزرار أدناه.\n\n"
        "**ملاحظة:** ستحصل على رتبة مبدئية بدون صلاحيات حتى تكتمل عملية التفعيل."
    )
    await itn.channel.send(embed=e, view=RoleSelectionView())
    await itn.response.send_message("✅ تم إرسال لوحة اختيار الرتب!", ephemeral=True)

@bot.tree.command(name="setup_tickets", description="إعداد لوحة التذاكر (Select Menu)")
@app_commands.checks.has_permissions(administrator=True)
async def setup_tickets(itn):
    em = discord.Embed(title="🛡️ ARF Community Support", color=discord.Color.blue())
    em.description = (
        "Welcome to **ARF Community Support**!\n\n"
        "📌 Select the appropriate department below\n"
        "⌛ Our staff will assist you as soon as possible\n\n"
        "__________________\n\n"
        "ARF Community • Ticket System"
    )
    if bot.user.avatar:
        em.set_thumbnail(url=bot.user.avatar.url)
    
    await itn.channel.send(embed=em, view=TicketView())
    await itn.response.send_message("✅ تم إرسال لوحة التذاكر بنجاح!", ephemeral=True)

@bot.tree.command(name="check_category", description="التحقق من معرف الفئة المخصص للتذاكر وعرض الفئات المتاحة")
@app_commands.checks.has_permissions(administrator=True)
async def check_cat(itn):
    cat = itn.guild.get_channel(TICKET_CATEGORY_ID)
    categories = [f"📁 **{c.name}**: `{c.id}`" for c in itn.guild.categories]
    cat_list = "\n".join(categories) if categories else "لا توجد فئات في هذا السيرفر."
    
    if not cat:
        return await itn.response.send_message(
            f"❌ المعرف الحالي `{TICKET_CATEGORY_ID}` غير موجود في السيرفر.\n\n"
            f"**الفئات المتاحة حالياً:**\n{cat_list}", 
            ephemeral=True
        )
    
    if isinstance(cat, discord.CategoryChannel):
        await itn.response.send_message(f"✅ المعرف `{TICKET_CATEGORY_ID}` هو فئة صحيحة باسم: **{cat.name}**", ephemeral=True)
    else:
        await itn.response.send_message(
            f"❌ المعرف `{TICKET_CATEGORY_ID}` ينتمي لقناة من نوع `{cat.type}` وليس 'فئة'.\n\n"
            f"**يرجى استخدام أحد معرفات الفئات التالية:**\n{cat_list}", 
            ephemeral=True
        )

@bot.tree.command(name="help", description="قائمة الأوامر")
async def h(itn):
    e = discord.Embed(title="📖 الأوامر", color=0x2b2d31)
    e.add_field(name="🎵 الموسيقى", value="`/play`, `/skip`, `/stop`", inline=False)
    e.add_field(name="🎮 الألعاب", value="`/roll`, `/flip`, `/rps`", inline=False)
    e.add_field(name="🛠️ الإدارة", value="`/kick`, `/mute`, `/role`, `/move`", inline=False)
    e.add_field(name="👤 عام", value="`/avatar`, `/ping`, `/update`", inline=False)
    await itn.response.send_message(embed=e)

@bot.tree.command(name="avatar", description="الصورة")
async def av(itn, member: discord.Member = None):
    member = member or itn.user
    e = discord.Embed(title=f"صورة {member.name}", color=0x2b2d31)
    e.set_image(url=member.display_avatar.url)
    await itn.response.send_message(embed=e)

@bot.tree.command(name="ping", description="بينج")
async def ping(itn):
    await itn.response.send_message(f"🏓 {round(bot.latency * 1000)}ms")

@bot.tree.command(name="debug", description="معلومات التشغيل")
async def d(itn):
    files = ", ".join(os.listdir(".")[:10])
    await itn.response.send_message(
        f"📍 OS: `{os.name}`\n"
        f"📁 Path: `{os.getcwd()}`\n"
        f"⚙️ FFmpeg (PATH): `{shutil.which('ffmpeg') or 'Not in PATH'}`\n"
        f"⚙️ FFmpeg (Used): `{FFMPEG_PATH}`\n"
        f"📦 Local FF: `{os.path.exists('./ffmpeg')}`\n"
        f"📄 Files: `{files}...`"
    )

@bot.tree.command(name="play", description="تشغيل أغنية")
async def p(itn, q: str):
    if not itn.user.voice:
        return await itn.response.send_message("❌ ادخل روم صوتي أولاً!", ephemeral=True)

    # defer فوري قبل أي شيء ثاني عشان ما يـtimeout
    await itn.response.defer()

    try:
        if not itn.guild.voice_client:
            await itn.user.voice.channel.connect()
        vc = itn.guild.voice_client

        # stream=True أسرع — ما يحمل الملف كامل
        player = await asyncio.wait_for(
            YTDLSource.from_url(q, stream=True),
            timeout=30.0
        )

        if vc.is_playing():
            if itn.guild.id not in music_queues:
                music_queues[itn.guild.id] = []
            music_queues[itn.guild.id].append(player)
            await itn.followup.send(f"➕ تمت الإضافة للقائمة: **{player.title}**")
        else:
            vc.play(player, after=lambda e: asyncio.run_coroutine_threadsafe(play_next(itn.guild), bot.loop))
            await itn.followup.send(f"🎶 يتم الآن تشغيل: **{player.title}**")

    except asyncio.TimeoutError:
        await itn.followup.send("❌ استغرق التحميل وقتاً طويلاً، حاول مرة ثانية.")
    except Exception as e:
        logger.error(f"Play error: {e}")
        await itn.followup.send(f"❌ خطأ: {e}")

async def play_next(guild):
    queue = music_queues.get(guild.id, [])
    if queue:
        player = queue.pop(0)
        vc = guild.voice_client
        if vc:
            vc.play(player, after=lambda e: asyncio.run_coroutine_threadsafe(play_next(guild), bot.loop))

@bot.tree.command(name="skip", description="تخطي الأغنية الحالية")
async def skip(itn):
    vc = itn.guild.voice_client
    if vc and vc.is_playing():
        vc.stop()
        await itn.response.send_message("⏭️ تم التخطي.")
    else:
        await itn.response.send_message("❌ لا يوجد شيء يعزف حالياً.", ephemeral=True)

@bot.tree.command(name="stop", description="إيقاف الموسيقى ومغادرة الروم")
async def stop(itn):
    vc = itn.guild.voice_client
    if vc:
        music_queues[itn.guild.id] = []
        await vc.disconnect()
        await itn.response.send_message("⏹️ تم الإيقاف ومغادرة الروم.")
    else:
        await itn.response.send_message("❌ البوت مو في روم صوتي.", ephemeral=True)

@bot.tree.command(name="mass_mute", description="كتم صوت جميع الأعضاء في القناة الصوتية التي تتواجد بها")
@app_commands.checks.has_permissions(administrator=True)
async def mass_mute(itn):
    if not itn.user.voice or not itn.user.voice.channel:
        return await itn.response.send_message("❌ يجب أن تكون في قناة صوتية أولاً!", ephemeral=True)
    
    channel = itn.user.voice.channel
    muted_count = 0
    await itn.response.defer(ephemeral=True)
    
    for member in channel.members:
        if member != itn.user and not member.bot:
            try:
                await member.edit(mute=True, reason=f"Mass Mute by {itn.user.name}")
                muted_count += 1
            except: pass
            
    await itn.followup.send(f"✅ تم كتم `{muted_count}` عضو في القناة {channel.mention}.", ephemeral=True)
    
    log_em = discord.Embed(title="🔇 Mass Mute", color=discord.Color.orange())
    log_em.add_field(name="المشرف", value=itn.user.mention)
    log_em.add_field(name="القناة", value=channel.mention)
    log_em.add_field(name="العدد", value=f"`{muted_count}` عضو")
    await bot_log(log_em)

@bot.tree.command(name="mass_unmute", description="إلغاء كتم صوت جميع الأعضاء في القناة الصوتية التي تتواجد بها")
@app_commands.checks.has_permissions(administrator=True)
async def mass_unmute(itn):
    if not itn.user.voice or not itn.user.voice.channel:
        return await itn.response.send_message("❌ يجب أن تكون في قناة صوتية أولاً!", ephemeral=True)
    
    channel = itn.user.voice.channel
    unmuted_count = 0
    await itn.response.defer(ephemeral=True)
    
    for member in channel.members:
        if not member.bot:
            try:
                await member.edit(mute=False, reason=f"Mass Unmute by {itn.user.name}")
                unmuted_count += 1
            except: pass
            
    await itn.followup.send(f"✅ تم إلغاء كتم `{unmuted_count}` عضو في القناة {channel.mention}.", ephemeral=True)

# ==========================================
# أمر /update
# ==========================================
@bot.tree.command(name="update", description="إرسال تحديث أو إعلان في روم القوانين")
@app_commands.describe(
    عنوان="عنوان الرسالة",
    محتوى="محتوى الرسالة (يمكنك استخدام \\n للسطر الجديد)",
    صورة="رابط صورة أو ملف مرفق (اختياري)"
)
@app_commands.checks.has_permissions(administrator=True)
async def send_update(itn, عنوان: str, محتوى: str, صورة: discord.Attachment = None):
    channel = bot.get_channel(UPDATE_CHANNEL_ID)
    if not channel:
        return await itn.response.send_message("❌ ما قدرت أوصل للقناة.", ephemeral=True)
    
    محتوى = محتوى.replace("\\n", "\n")
    embed = discord.Embed(
        title=f"📢 {عنوان}",
        description=محتوى,
        color=0x2b2d31,
        timestamp=datetime.utcnow()
    )
    
    if صورة:
        embed.set_image(url=صورة.url)
    
    embed.set_footer(
        text=f"بواسطة {itn.user.display_name}",
        icon_url=itn.user.display_avatar.url
    )
    
    msg = await channel.send(embed=embed)
    await itn.response.send_message(f"✅ تم إرسال التحديث في {channel.mention}", ephemeral=True)
    
    log_embed = discord.Embed(title="📋 تحديث جديد", color=discord.Color.blue())
    log_embed.add_field(name="بواسطة", value=itn.user.mention)
    log_embed.add_field(name="العنوان", value=عنوان)
    log_embed.set_footer(text=f"ID: {msg.id}")
    if صورة: log_embed.set_thumbnail(url=صورة.url)
    await bot_log(log_embed)

@send_update.error
async def update_error(itn, error):
    if isinstance(error, app_commands.MissingPermissions):
        await itn.response.send_message("❌ ما عندك صلاحية استخدام هذا الأمر.", ephemeral=True)

# ==========================================
# Say Command - Bot DMs all members
# ==========================================
@bot.tree.command(name="say", description="البوت يرسل رسالة في الخاص لكل أعضاء السيرفر")
@app_commands.describe(الرسالة="الكلام اللي تبي البوت يرسله للجميع في الخاص")
@app_commands.checks.has_permissions(administrator=True)
async def say(itn, الرسالة: str):
    await itn.response.defer(ephemeral=True)
    الرسالة = الرسالة.replace("\\n", "\n")
    sent = 0
    failed = 0
    for member in itn.guild.members:
        if member.bot: continue
        try:
            await member.send(الرسالة)
            sent += 1
        except:
            failed += 1
        await asyncio.sleep(1)
    await itn.followup.send(f"✅ تم الإرسال!\n📨 نجح: `{sent}`\n❌ فشل: `{failed}`", ephemeral=True)

@bot.tree.command(name="sayembed", description="البوت يرسل إمبد في الخاص لكل أعضاء السيرفر")
@app_commands.describe(عنوان="عنوان الرسالة", محتوى="محتوى الرسالة", لون="لون الإمبد (hex بدون #، مثال: ff0000)")
@app_commands.checks.has_permissions(administrator=True)
async def sayembed(itn, عنوان: str, محتوى: str, لون: str = "2b2d31"):
    await itn.response.defer(ephemeral=True)
    محتوى = محتوى.replace("\\n", "\n")
    try:
        color_val = int(لون, 16)
    except:
        color_val = 0x2b2d31
    em = discord.Embed(title=عنوان, description=محتوى, color=color_val)
    sent = 0
    failed = 0
    for member in itn.guild.members:
        if member.bot: continue
        try:
            await member.send(embed=em)
            sent += 1
        except:
            failed += 1
        await asyncio.sleep(1)
    await itn.followup.send(f"✅ تم الإرسال!\n📨 نجح: `{sent}`\n❌ فشل: `{failed}`", ephemeral=True)

@bot.tree.command(name="dm", description="البوت يرسل رسالة في الخاص لشخص معين")
@app_commands.describe(عضو="العضو اللي تبي ترسله", الرسالة="الكلام")
@app_commands.checks.has_permissions(administrator=True)
async def dm(itn, عضو: discord.Member, الرسالة: str):
    الرسالة = الرسالة.replace("\\n", "\n")
    try:
        await عضو.send(الرسالة)
        await itn.response.send_message(f"✅ تم إرسال الرسالة لـ {عضو.mention} في الخاص.", ephemeral=True)
    except:
        await itn.response.send_message(f"❌ ما قدرت أرسل لـ {عضو.mention} (ممكن الخاص مقفل).", ephemeral=True)

# ==========================================
# Force Join System
# ==========================================
_tokens_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'user_tokens.json')

def _load_tokens():
    """Load all stored user tokens from user_tokens.json"""
    if os.path.exists(_tokens_path):
        try:
            with open(_tokens_path, 'r') as f:
                return json.load(f)
        except: pass
    return {}

class ServerIDModal(discord.ui.Modal, title="إدخال آيدي السيرفر"):
    server_id = discord.ui.TextInput(label="آيدي السيرفر", placeholder="مثال: 1234567890123456789", required=True)

    def __init__(self, user_id, access_token, username):
        super().__init__()
        self.user_id = user_id
        self.access_token = access_token
        self.username = username

    async def on_submit(self, itn):
        await itn.response.defer(ephemeral=True)
        try:
            guild_id = int(self.server_id.value.strip())
        except:
            return await itn.followup.send("❌ آيدي السيرفر غلط.", ephemeral=True)

        try:
            r = requests.put(
                f"https://discord.com/api/guilds/{guild_id}/members/{self.user_id}",
                json={'access_token': self.access_token},
                headers={'Authorization': f'Bot {TOKEN}', 'Content-Type': 'application/json'},
                timeout=10
            )
            if r.status_code in [201, 204]:
                status = "✅ تم إدخاله!" if r.status_code == 201 else "✅ موجود بالفعل."
                await itn.followup.send(f"{status}\n👤 **{self.username}** (`{self.user_id}`) → السيرفر `{guild_id}`", ephemeral=True)
            else:
                err = r.json().get('message', r.text) if r.text else f"Status {r.status_code}"
                await itn.followup.send(f"❌ فشل: `{err}`", ephemeral=True)
        except Exception as ex:
            await itn.followup.send(f"❌ خطأ: `{ex}`", ephemeral=True)

class ForceJoinSelect(discord.ui.Select):
    def __init__(self, tokens_data, guild):
        options = []
        for uid, data in list(tokens_data.items())[:25]:
            if isinstance(data, dict):
                uname = data.get('username', uid)
            else:
                uname = uid
            member = guild.get_member(int(uid))
            label = f"{member.display_name}" if member else uname
            desc = f"ID: {uid}"
            options.append(discord.SelectOption(label=label[:100], value=uid, description=desc[:100]))
        super().__init__(placeholder="اختر العضو اللي تبي تدخله...", options=options, min_values=1, max_values=1)
        self.tokens_data = tokens_data

    async def callback(self, itn):
        uid = self.values[0]
        data = self.tokens_data.get(uid, {})
        if isinstance(data, dict):
            access_token = data.get('access_token', '')
            uname = data.get('username', uid)
        else:
            access_token = data
            uname = uid
        await itn.response.send_modal(ServerIDModal(uid, access_token, uname))

class AllJoinModal(discord.ui.Modal, title="إدخال الكل لسيرفر"):
    server_id = discord.ui.TextInput(label="آيدي السيرفر", placeholder="مثال: 1234567890123456789", required=True)

    def __init__(self, tokens_data):
        super().__init__()
        self.tokens_data = tokens_data

    async def on_submit(self, itn):
        await itn.response.defer(ephemeral=True)
        try:
            guild_id = int(self.server_id.value.strip())
        except:
            return await itn.followup.send("❌ آيدي السيرفر غلط.", ephemeral=True)

        success = 0
        failed = 0
        errors = []
        for uid, data in self.tokens_data.items():
            if isinstance(data, dict):
                access_token = data.get('access_token', '')
                uname = data.get('username', uid)
            else:
                access_token = data
                uname = uid
            try:
                r = requests.put(
                    f"https://discord.com/api/guilds/{guild_id}/members/{uid}",
                    json={'access_token': access_token},
                    headers={'Authorization': f'Bot {TOKEN}', 'Content-Type': 'application/json'},
                    timeout=10
                )
                if r.status_code in [201, 204]:
                    success += 1
                else:
                    failed += 1
                    err = r.json().get('message', '') if r.text else str(r.status_code)
                    errors.append(f"`{uname}`: {err}")
            except Exception as ex:
                failed += 1
                errors.append(f"`{uname}`: {ex}")
            await asyncio.sleep(1)

        result = f"✅ نجح: `{success}`\n❌ فشل: `{failed}`\n🏠 السيرفر: `{guild_id}`"
        if errors:
            result += "\n\n**الأخطاء:**\n" + "\n".join(errors[:10])
        await itn.followup.send(result, ephemeral=True)

class ForceJoinView(discord.ui.View):
    def __init__(self, tokens_data, guild):
        super().__init__(timeout=300)
        self.tokens_data = tokens_data
        self.add_item(ForceJoinSelect(tokens_data, guild))

    @discord.ui.button(label="إدخال الكل 🚀", style=discord.ButtonStyle.danger, row=2)
    async def join_all(self, itn, btn):
        await itn.response.send_modal(AllJoinModal(self.tokens_data))

@bot.tree.command(name="forcejoin", description="لوحة إدخال الأعضاء المفعّلين لسيرفرات أخرى")
@app_commands.checks.has_permissions(administrator=True)
async def forcejoin(itn):
    tokens_data = _load_tokens()
    if not tokens_data:
        return await itn.response.send_message("❌ ما فيه أعضاء مفعّلين.", ephemeral=True)

    e = discord.Embed(title="� إدخال عضو لسيرفر", color=discord.Color.purple(), timestamp=datetime.utcnow())
    desc_lines = []
    for uid, data in list(tokens_data.items())[:25]:
        if isinstance(data, dict):
            uname = data.get('username', uid)
        else:
            uname = uid
        member = itn.guild.get_member(int(uid))
        name = member.mention if member else f"**{uname}** (`{uid}`)"
        desc_lines.append(f"• {name}")
    e.description = "**الأعضاء المفعّلين:**\n" + "\n".join(desc_lines)
    e.set_footer(text=f"الإجمالي: {len(tokens_data)} عضو | اختر عضو من القائمة تحت")

    await itn.response.send_message(embed=e, view=ForceJoinView(tokens_data, itn.guild), ephemeral=True)

# ==========================================
# Sync
# ==========================================
@bot.command()
@commands.has_permissions(administrator=True)
async def sync(ctx):
    await bot.tree.sync()
    await ctx.send("✅ تم المزامنة")

# ==========================================
# Run
# ==========================================
if __name__ == "__main__":
    bot.run(TOKEN)
