import os
import json
import random
import asyncio
import datetime
from io import BytesIO
import discord
from discord.ext import commands, tasks
from discord import app_commands
from PIL import Image, ImageDraw

# ==========================================
# CONFIGURATION & CONSTANTS
# ==========================================
TOKEN = os.getenv("DISCORD_TOKEN")

AUTO_JOIN_ROLE_ID = 1565705526950625493
NORMAL_MM_ROLE_ID = 1565705526308900874
OG_MM_ROLE_ID = 1573874315252731975
NEWHIRE_ROLE_ID = 1565705528468836492
SUPPORT_ROLE_ID = 1565705524090114109
MOD_LOG_CHANNEL_ID = 1581717675858464939

DATA_FILE = "trustbridge_data.json"
FLOP_IMAGE_FILE = "IMAGE001.png"

# ==========================================
# DATA PERSISTENCE HELPERS
# ==========================================
def load_data():
    if not os.path.exists(DATA_FILE):
        default_data = {
            "close_log_channel": None,
            "newhire_channel": None,
            "mm_category": None,
            "support_category": None,
            "flop_message": "⚠️ **TRUSTBRIDGE SECURITY NOTICE** ⚠️\nYou have been flagged during a middleman session. Choose an option below immediately:",
            "vouches": {},
            "warnings": {},
            "vouch_config": {
                "active": False,
                "mm_role": None,
                "trader1_role": None,
                "trader2_role": None,
                "channel_id": None,
                "interval_minutes": 15
            }
        }
        save_data(default_data)
        return default_data
    with open(DATA_FILE, "r", encoding="utf-8") as f:
        return json.load(f)

def save_data(data):
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=4)

# ==========================================
# IMAGE GENERATORS (RECEIPT & DEFAULT IMAGE)
# ==========================================
def ensure_flop_image():
    if not os.path.exists(FLOP_IMAGE_FILE):
        img = Image.new("RGB", (800, 350), color=(24, 26, 32))
        draw = ImageDraw.Draw(img)
        draw.rectangle([15, 15, 785, 335], outline=(220, 53, 69), width=5)
        draw.text((220, 120), "TRUSTBRIDGE NOTICE", fill=(255, 255, 255))
        draw.text((180, 175), "Replace IMAGE001.png with your custom banner!", fill=(200, 200, 200))
        img.save(FLOP_IMAGE_FILE)

def generate_vouch_receipt(mm_name: str, t1_name: str, t2_name: str, vouch_num: int):
    img = Image.new("RGB", (750, 420), color=(18, 22, 30))
    draw = ImageDraw.Draw(img)
    
    # Borders & Accents
    draw.rectangle([12, 12, 738, 408], outline=(46, 204, 113), width=4)
    draw.rectangle([12, 12, 738, 80], fill=(30, 39, 52))
    
    # Text
    draw.text((35, 35), "TRUSTBRIDGE VERIFIED MIDDLEMAN RECEIPT", fill=(46, 204, 113))
    draw.text((560, 35), f"TX #{random.randint(100000, 999999)}", fill=(180, 190, 200))
    
    y = 110
    lines = [
        f"STATUS:        COMPLETED & VERIFIED",
        f"MIDDLEMAN:     {mm_name}",
        f"TRADER 1:      {t1_name}",
        f"TRADER 2:      {t2_name}",
        f"TOTAL VOUCHES: {vouch_num}",
        f"TIMESTAMP:     {datetime.datetime.utcnow().strftime('%Y-%m-%d %H:%M UTC')}"
    ]
    for line in lines:
        draw.text((40, y), line, fill=(240, 244, 248))
        y += 42

    draw.line([(40, 365), (710, 365)], fill=(60, 70, 85), width=2)
    draw.text((40, 378), "Secured by Trustbridge Automated Escrow Verification", fill=(130, 145, 165))
    
    buf = BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    return buf

def get_vouch_title(count: int) -> str:
    if count > 1000:
        return "👑 The Ruler of Middle Man"
    elif count > 200:
        return "🔥 OG Middle Man"
    elif count > 100:
        return "🛡️ Trusted Middleman"
    else:
        return "🔰 Apprentice Middleman"

async def log_mod_action(guild: discord.Guild, title: str, description: str, color=discord.Color.orange()):
    channel = guild.get_channel(MOD_LOG_CHANNEL_ID)
    if channel:
        embed = discord.Embed(title=title, description=description, color=color, timestamp=datetime.datetime.utcnow())
        embed.set_footer(text="Trustbridge Moderation Log")
        await channel.send(embed=embed)

# ==========================================
# BOT SETUP
# ==========================================
intents = discord.Intents.all()

class TrustbridgeBot(commands.Bot):
    def __init__(self):
        super().__init__(command_prefix="!", intents=intents, help_command=None)

    async def setup_hook(self):
        self.add_view(MMPanelView())
        self.add_view(SupportPanelView())
        self.add_view(TicketControlView(ticket_type="mm_normal"))
        self.add_view(TicketControlView(ticket_type="mm_og"))
        self.add_view(TicketControlView(ticket_type="support"))
        self.auto_vouch_loop.start()
        await self.tree.sync()

    @tasks.loop(minutes=1)
    async def auto_vouch_loop(self):
        data = load_data()
        cfg = data.get("vouch_config", {})
        if not cfg.get("active"):
            return
        
        now_min = int(datetime.datetime.utcnow().timestamp() // 60)
        interval = cfg.get("interval_minutes", 15)
        if now_min % interval != 0:
            return

        channel = self.get_channel(cfg.get("channel_id"))
        if not channel:
            return
        guild = channel.guild
        mm_role = guild.get_role(cfg.get("mm_role"))
        t1_role = guild.get_role(cfg.get("trader1_role"))
        t2_role = guild.get_role(cfg.get("trader2_role"))

        if not (mm_role and t1_role and t2_role):
            return
        if not (mm_role.members and t1_role.members and t2_role.members):
            return

        mm = random.choice(mm_role.members)
        t1 = random.choice(t1_role.members)
        t2_candidates = [m for m in t2_role.members if m.id != t1.id] or t2_role.members
        t2 = random.choice(t2_candidates)

        uid = str(mm.id)
        data["vouches"][uid] = data["vouches"].get(uid, 0) + 1
        v_count = data["vouches"][uid]
        save_data(data)

        receipt_buf = generate_vouch_receipt(mm.display_name, t1.display_name, t2.display_name, v_count)
        file = discord.File(receipt_buf, filename="vouch_receipt.png")
        
        embed = discord.Embed(
            title="✅ New Verified Middleman Vouch!",
            description=f"**Middleman:** {mm.mention} ({get_vouch_title(v_count)})\n**Trader 1:** {t1.mention}\n**Trader 2:** {t2.mention}\n**Total Vouches:** `{v_count}`",
            color=discord.Color.green(),
            timestamp=datetime.datetime.utcnow()
        )
        embed.set_image(url="attachment://vouch_receipt.png")
        await channel.send(content=f"{mm.mention} {t1.mention} {t2.mention}", embed=embed, file=file)

    @auto_vouch_loop.before_loop
    async def before_vouch_loop(self):
        await self.wait_until_ready()

bot = TrustbridgeBot()

# ==========================================
# EVENTS: AUTO-ROLE & NEW HIRE ANNOUNCEMENT
# ==========================================
@bot.event
async def on_ready():
    ensure_flop_image()
    print(f"Logged in as {bot.user} (ID: {bot.user.id}) - Trustbridge Bot Online!")

@bot.event
async def on_member_join(member: discord.Member):
    role = member.guild.get_role(AUTO_JOIN_ROLE_ID)
    if role:
        try:
            await member.add_roles(role, reason="Trustbridge Auto-Role on Join")
        except discord.Forbidden:
            print(f"Missing permissions to assign auto-role to {member}")

@bot.event
async def on_member_update(before: discord.Member, after: discord.Member):
    before_roles = set(r.id for r in before.roles)
    after_roles = set(r.id for r in after.roles)
    if NEWHIRE_ROLE_ID not in before_roles and NEWHIRE_ROLE_ID in after_roles:
        data = load_data()
        ch_id = data.get("newhire_channel")
        if ch_id:
            channel = after.guild.get_channel(ch_id)
            if channel:
                embed = discord.Embed(
                    title="🎉 Welcome Our New Hire!",
                    description=f"Everyone welcome {after.mention} to the **Trustbridge** team! They have officially received <@&{NEWHIRE_ROLE_ID}>.",
                    color=discord.Color.gold(),
                    timestamp=datetime.datetime.utcnow()
                )
                embed.set_thumbnail(url=after.display_avatar.url)
                await channel.send(content=after.mention, embed=embed)

# ==========================================
# HELP COMMAND
# ==========================================
@bot.tree.command(name="help", description="View all Trustbridge bot commands and features")
async def help_cmd(interaction: discord.Interaction):
    embed = discord.Embed(
        title="📖 Trustbridge Bot — Command Guide",
        description="Here is the full list of commands available on **Trustbridge**:",
        color=discord.Color.blurple(),
        timestamp=datetime.datetime.utcnow()
    )
    if interaction.guild and interaction.guild.icon:
        embed.set_thumbnail(url=interaction.guild.icon.url)

    embed.add_field(
        name="🤝 Middleman & Support Tickets",
        value=(
            "`/setup_panels` — Deploy MM & Support panels and set ticket categories
"
            "`/add @user` — Add a user to the current ticket
"
            "`/remove @user` — Remove a user from the current ticket
"
            "`/close [reason]` — Close the ticket, save transcript & send logs
"
            "`/closeassign #channel` — Set the channel for closed ticket logs"
        ),
        inline=False
    )

    embed.add_field(
        name="🏆 Vouches & Profiles",
        value=(
            "`/vouches [@user]` — Check vouch count, rank title & PFP
"
            "`/setvouch @user <count>` — Set vouch count & assign MM title
"
            "`/vouchregister` — Configure & deploy automated vouch receipts
"
            "`/profile [@user]` — View roles, Discord/Server join dates & PFP"
        ),
        inline=False
    )

    embed.add_field(
        name="⚠️ Flop & New Hire System",
        value=(
            "`/flop @user` — Send public flop alert with `IMAGE001.png` & action buttons
"
            "`/flopregister` — Register the custom text message for `/flop`
"
            "`/newhire #channel` — Set channel for new hire role announcements"
        ),
        inline=False
    )

    embed.add_field(
        name="🛡️ Moderation & Utility (Logged)",
        value=(
            "`/say <message>` — Send a Magnum announcement embed with server PFP
"
            "`/warn @user <reason>` — Warn a member
"
            "`/unwarn @user [number]` — Remove a warning from a member
"
            "`/warnings @user` — View a member's warning history
"
            "`/promo @user @role` / `/demo @user @role` — Promote or demote a user
"
            "`/mute @user <mins>` / `/unmute @user` — Timeout or untimeout a user
"
            "`/kick @user [reason]` — Kick a member
"
            "`/ban @user [reason]` / `/unban <user_id>` — Ban or unban a user
"
            "`/purge <amount>` — Bulk delete messages
"
            "`/lock` / `/unlock` — Lock or unlock the current channel"
        ),
        inline=False
    )

    embed.set_footer(text="Trustbridge Middleman & Security System")
    await interaction.response.send_message(embed=embed)

# ==========================================
# TICKET SYSTEM (MM & SUPPORT)
# ==========================================
class MMTradeModal(discord.ui.Modal, title="Trustbridge Middleman Details"):
    giving = discord.ui.TextInput(
        label="What are you giving?",
        placeholder="e.g., $50 LTC / Limited Item X",
        style=discord.TextStyle.paragraph,
        required=True
    )
    receiving = discord.ui.TextInput(
        label="What are you receiving?",
        placeholder="e.g., Account Y / $50 PayPal",
        style=discord.TextStyle.paragraph,
        required=True
    )

    def __init__(self, mm_type: str, partner: discord.Member):
        super().__init__()
        self.mm_type = mm_type
        self.partner = partner

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        guild = interaction.guild
        data = load_data()
        
        is_og = self.mm_type == "og"
        role_id = OG_MM_ROLE_ID if is_og else NORMAL_MM_ROLE_ID
        mm_role = guild.get_role(role_id)
        cat_id = data.get("mm_category")
        category = guild.get_channel(cat_id) if cat_id else None

        overwrites = {
            guild.default_role: discord.PermissionOverwrite(view_channel=False),
            interaction.user: discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True),
            self.partner: discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True),
            guild.me: discord.PermissionOverwrite(view_channel=True, send_messages=True, manage_channels=True)
        }
        if mm_role:
            overwrites[mm_role] = discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True)

        prefix = "og-mm" if is_og else "mm"
        channel = await guild.create_text_channel(
            name=f"{prefix}-{interaction.user.name}",
            category=category,
            overwrites=overwrites,
            topic=f"Creator:{interaction.user.id}|Partner:{self.partner.id}|Type:{self.mm_type}|ClaimedBy:None"
        )

        fee_note = "⚠️ **Fee Notice:** OG Middleman service requires a service fee." if is_og else "✅ **Fee Notice:** Regular Middleman service is **FREE (0% Fees)**."
        embed = discord.Embed(
            title=f"🤝 Trustbridge {'OG' if is_og else 'Regular'} Middleman Ticket",
            description=f"{fee_note}\n\n**Requester:** {interaction.user.mention}\n**Trading Partner:** {self.partner.mention}\n\n**Giving:**\n```{self.giving.value}```\n**Receiving:**\n```{self.receiving.value}```",
            color=discord.Color.gold() if is_og else discord.Color.blurple(),
            timestamp=datetime.datetime.utcnow()
        )
        embed.set_footer(text="A Middleman will claim this ticket shortly.")

        view = TicketControlView(ticket_type="mm_og" if is_og else "mm_normal")
        ping_text = f"<@&{role_id}> | {interaction.user.mention} & {self.partner.mention}"
        await channel.send(content=ping_text, embed=embed, view=view)
        await interaction.followup.send(f"✅ Your middleman ticket has been created: {channel.mention}", ephemeral=True)

class PartnerSelectView(discord.ui.View):
    def __init__(self, mm_type: str):
        super().__init__(timeout=120)
        self.mm_type = mm_type

    @discord.ui.select(cls=discord.ui.UserSelect, placeholder="Search & select your trading partner...", min_values=1, max_values=1)
    async def select_partner(self, interaction: discord.Interaction, select: discord.ui.UserSelect):
        partner = select.values[0]
        if isinstance(partner, discord.User):
            partner = interaction.guild.get_member(partner.id)
        if not partner or partner.bot or partner.id == interaction.user.id:
            return await interaction.response.send_message("❌ Please select a valid human trading partner (not yourself or a bot).", ephemeral=True)
        await interaction.response.send_modal(MMTradeModal(self.mm_type, partner))

class MMTypeSelect(discord.ui.Select):
    def __init__(self):
        options = [
            discord.SelectOption(
                label="Regular Middleman",
                value="normal",
                description="Standard trusted middleman service — NO FEES (Free)",
                emoji="🛡️"
            ),
            discord.SelectOption(
                label="OG Middleman",
                value="og",
                description="High-tier senior middleman — Requires small service fee",
                emoji="👑"
            )
        ]
        super().__init__(placeholder="Choose Middleman Tier...", min_values=1, max_values=1, options=options, custom_id="mm_tier_select")

    async def callback(self, interaction: discord.Interaction):
        tier = self.values[0]
        fee_info = "You selected **OG Middleman** (Note: requires a service fee)." if tier == "og" else "You selected **Regular Middleman** (No fees required)."
        await interaction.response.send_message(
            f"{fee_info}\nNow search and select your **trading partner** from the dropdown below:",
            view=PartnerSelectView(tier),
            ephemeral=True
        )

class MMPanelView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)
        self.add_item(MMTypeSelect())

class SupportPanelView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="Open Support", style=discord.ButtonStyle.primary, emoji="🎫", custom_id="open_support_btn")
    async def open_support(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer(ephemeral=True)
        guild = interaction.guild
        data = load_data()
        support_role = guild.get_role(SUPPORT_ROLE_ID)
        cat_id = data.get("support_category")
        category = guild.get_channel(cat_id) if cat_id else None

        overwrites = {
            guild.default_role: discord.PermissionOverwrite(view_channel=False),
            interaction.user: discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True),
            guild.me: discord.PermissionOverwrite(view_channel=True, send_messages=True, manage_channels=True)
        }
        if support_role:
            overwrites[support_role] = discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True)

        channel = await guild.create_text_channel(
            name=f"support-{interaction.user.name}",
            category=category,
            overwrites=overwrites,
            topic=f"Creator:{interaction.user.id}|Type:support|ClaimedBy:None"
        )

        embed = discord.Embed(
            title="🎫 Trustbridge Support Ticket",
            description=f"Hello {interaction.user.mention}, please describe your issue in detail. Our support team will assist you shortly.",
            color=discord.Color.teal(),
            timestamp=datetime.datetime.utcnow()
        )
        view = TicketControlView(ticket_type="support")
        await channel.send(content=f"<@&{SUPPORT_ROLE_ID}> | {interaction.user.mention}", embed=embed, view=view)
        await interaction.followup.send(f"✅ Support ticket created: {channel.mention}", ephemeral=True)

class TicketControlView(discord.ui.View):
    def __init__(self, ticket_type: str = "mm_normal"):
        super().__init__(timeout=None)
        self.ticket_type = ticket_type

    def _get_staff_role_id(self, channel: discord.TextChannel) -> int:
        topic = channel.topic or ""
        if "Type:og" in topic or self.ticket_type == "mm_og":
            return OG_MM_ROLE_ID
        elif "Type:support" in topic or self.ticket_type == "support":
            return SUPPORT_ROLE_ID
        return NORMAL_MM_ROLE_ID

    @discord.ui.button(label="Claim Ticket", style=discord.ButtonStyle.success, emoji="✋", custom_id="ticket_claim_btn")
    async def claim_ticket(self, interaction: discord.Interaction, button: discord.ui.Button):
        channel = interaction.channel
        role_id = self._get_staff_role_id(channel)
        staff_role = interaction.guild.get_role(role_id)

        if staff_role not in interaction.user.roles and not interaction.user.guild_permissions.administrator:
            return await interaction.response.send_message(f"❌ Only members with <@&{role_id}> can claim this ticket.", ephemeral=True)

        topic = channel.topic or ""
        if "ClaimedBy:" in topic and not topic.endswith("ClaimedBy:None"):
            return await interaction.response.send_message("❌ This ticket is already claimed!", ephemeral=True)

        # Hide from other staff role members, allow claimer
        if staff_role:
            await channel.set_permissions(staff_role, view_channel=False)
        await channel.set_permissions(interaction.user, view_channel=True, send_messages=True, read_message_history=True)

        new_topic = topic.replace("ClaimedBy:None", f"ClaimedBy:{interaction.user.id}")
        await channel.edit(topic=new_topic)

        embed = discord.Embed(
            description=f"✅ Ticket claimed by {interaction.user.mention}. Other staff members can no longer view this channel.",
            color=discord.Color.green()
        )
        await interaction.response.send_message(embed=embed)

    @discord.ui.button(label="Unclaim Ticket", style=discord.ButtonStyle.secondary, emoji="🔓", custom_id="ticket_unclaim_btn")
    async def unclaim_ticket(self, interaction: discord.Interaction, button: discord.ui.Button):
        channel = interaction.channel
        role_id = self._get_staff_role_id(channel)
        staff_role = interaction.guild.get_role(role_id)
        topic = channel.topic or ""

        if f"ClaimedBy:{interaction.user.id}" not in topic and not interaction.user.guild_permissions.administrator:
            return await interaction.response.send_message("❌ Only the user who claimed this ticket (or an Admin) can unclaim it.", ephemeral=True)

        # Restore visibility to staff role
        if staff_role:
            await channel.set_permissions(staff_role, view_channel=True, send_messages=True, read_message_history=True)
        await channel.set_permissions(interaction.user, overwrite=None)

        parts = topic.split("ClaimedBy:")
        new_topic = f"{parts[0]}ClaimedBy:None" if len(parts) > 1 else topic
        await channel.edit(topic=new_topic)

        embed = discord.Embed(
            description=f"🔓 Ticket unclaimed by {interaction.user.mention}. <@&{role_id}> can now claim it!",
            color=discord.Color.orange()
        )
        await interaction.response.send_message(content=f"<@&{role_id}>", embed=embed)

# ==========================================
# FLOP SYSTEM VIEWS
# ==========================================
class FlopRoleApprovalView(discord.ui.View):
    def __init__(self, target_user: discord.Member):
        super().__init__(timeout=600)
        self.target_user = target_user

    @discord.ui.button(label="Yes", style=discord.ButtonStyle.success, emoji="✅")
    async def approve_role(self, interaction: discord.Interaction, button: discord.ui.Button):
        mm_normal = interaction.guild.get_role(NORMAL_MM_ROLE_ID)
        mm_og = interaction.guild.get_role(OG_MM_ROLE_ID)
        if not (mm_normal in interaction.user.roles or mm_og in interaction.user.roles or interaction.user.guild_permissions.administrator):
            return await interaction.response.send_message("❌ Only Middlemen can approve this.", ephemeral=True)

        role = interaction.guild.get_role(NEWHIRE_ROLE_ID)
        if role:
            await self.target_user.add_roles(role, reason=f"Approved via Flop Join Us by {interaction.user}")
            await interaction.response.edit_message(content=f"✅ {interaction.user.mention} approved! {self.target_user.mention} has been given <@&{NEWHIRE_ROLE_ID}>.", view=None)
        else:
            await interaction.response.send_message("❌ Role ID not found on server.", ephemeral=True)

    @discord.ui.button(label="No", style=discord.ButtonStyle.danger, emoji="✖️")
    async def deny_role(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.edit_message(content=f"❌ {interaction.user.mention} declined giving the role to {self.target_user.mention}.", view=None)

class FlopBanConfirmView(discord.ui.View):
    def __init__(self, target_user: discord.Member):
        super().__init__(timeout=600)
        self.target_user = target_user

    @discord.ui.button(label="Ban", style=discord.ButtonStyle.danger, emoji="🔨")
    async def confirm_ban(self, interaction: discord.Interaction, button: discord.ui.Button):
        mm_normal = interaction.guild.get_role(NORMAL_MM_ROLE_ID)
        mm_og = interaction.guild.get_role(OG_MM_ROLE_ID)
        if not (mm_normal in interaction.user.roles or mm_og in interaction.user.roles or interaction.user.guild_permissions.administrator):
            return await interaction.response.send_message("❌ Only Middlemen can confirm this ban.", ephemeral=True)

        try:
            await self.target_user.ban(reason=f"Selected Get Banned in Flop prompt (Confirmed by {interaction.user})")
            await interaction.response.edit_message(content=f"🔨 **{self.target_user}** has been banned by {interaction.user.mention}.", view=None)
            await log_mod_action(interaction.guild, "🔨 Member Banned (Flop)", f"**User:** {self.target_user.mention} (`{self.target_user.id}`)\n**Confirmed By:** {interaction.user.mention}", discord.Color.red())
        except discord.Forbidden:
            await interaction.response.send_message("❌ Bot lacks permission to ban this user.", ephemeral=True)

class FlopActionView(discord.ui.View):
    def __init__(self, target_user: discord.Member):
        super().__init__(timeout=None)
        self.target_user = target_user

    @discord.ui.button(label="Join Us", style=discord.ButtonStyle.success, emoji="🤝")
    async def join_us(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.target_user.id:
            return await interaction.response.send_message("❌ Only the pinged user can click these buttons.", ephemeral=True)

        await interaction.response.send_message(
            content=f"<@&{NORMAL_MM_ROLE_ID}> <@&{OG_MM_ROLE_ID}> — {self.target_user.mention} has selected **Join Us**! Would you like to give them the <@&{NEWHIRE_ROLE_ID}> role?",
            view=FlopRoleApprovalView(self.target_user)
        )

    @discord.ui.button(label="Get Banned", style=discord.ButtonStyle.danger, emoji="🔨")
    async def get_banned(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.target_user.id:
            return await interaction.response.send_message("❌ Only the pinged user can click these buttons.", ephemeral=True)

        await interaction.response.send_message(
            content=f"<@&{NORMAL_MM_ROLE_ID}> <@&{OG_MM_ROLE_ID}> — {self.target_user.mention} selected **Get Banned**. Confirm ban?",
            view=FlopBanConfirmView(self.target_user)
        )

# ==========================================
# SLASH COMMANDS: SETUP & PANELS
# ==========================================
@bot.tree.command(name="setup_panels", description="Deploy the Middleman Request Panel and Support Panel")
@app_commands.describe(
    mm_channel="Channel to post the Middleman Request Panel",
    support_channel="Channel to post the Support Panel",
    mm_category="Category where Middleman tickets will be created",
    support_category="Category where Support tickets will be created"
)
@app_commands.checks.has_permissions(administrator=True)
async def setup_panels(
    interaction: discord.Interaction,
    mm_channel: discord.TextChannel,
    support_channel: discord.TextChannel,
    mm_category: discord.CategoryChannel,
    support_category: discord.CategoryChannel
):
    data = load_data()
    data["mm_category"] = mm_category.id
    data["support_category"] = support_category.id
    save_data(data)

    mm_embed = discord.Embed(
        title="🤝 Trustbridge Middleman Service",
        description=(
            "Need a safe, verified middleman for your trade? Select your tier below:\n\n"
            "🛡️ **Regular Middleman** — **FREE (0% Fees)**\n"
            "👑 **OG Middleman** — **Small Fee Required** (Senior high-vouch MMs)\n\n"
            "*After selecting a tier, choose your trading partner and enter trade details.*"
        ),
        color=discord.Color.blurple()
    )
    if interaction.guild.icon:
        mm_embed.set_thumbnail(url=interaction.guild.icon.url)
    await mm_channel.send(embed=mm_embed, view=MMPanelView())

    sup_embed = discord.Embed(
        title="🎫 Trustbridge Support Center",
        description="Have questions, need assistance, or want to report an issue? Click **Open Support** below to speak with our team.",
        color=discord.Color.teal()
    )
    if interaction.guild.icon:
        sup_embed.set_thumbnail(url=interaction.guild.icon.url)
    await support_channel.send(embed=sup_embed, view=SupportPanelView())

    await interaction.response.send_message("✅ Panels deployed and ticket categories saved!", ephemeral=True)

@bot.tree.command(name="closeassign", description="Assign the channel where closed ticket logs and reasons are sent")
@app_commands.checks.has_permissions(administrator=True)
async def closeassign(interaction: discord.Interaction, channel: discord.TextChannel):
    data = load_data()
    data["close_log_channel"] = channel.id
    save_data(data)
    await interaction.response.send_message(f"✅ Ticket close logs will now be sent to {channel.mention}.", ephemeral=True)

@bot.tree.command(name="newhire", description="Assign the channel for New Hire announcements")
@app_commands.checks.has_permissions(administrator=True)
async def newhire(interaction: discord.Interaction, channel: discord.TextChannel):
    data = load_data()
    data["newhire_channel"] = channel.id
    save_data(data)
    await interaction.response.send_message(f"✅ New hire announcements will now be posted in {channel.mention}.", ephemeral=True)

# ==========================================
# SLASH COMMANDS: TICKET MANAGEMENT
# ==========================================
@bot.tree.command(name="close", description="Close the current ticket and send logs + reason")
@app_commands.describe(reason="Reason for closing the ticket")
async def close_ticket(interaction: discord.Interaction, reason: str = "Trade completed / Issue resolved"):
    channel = interaction.channel
    if not (channel.name.startswith("mm-") or channel.name.startswith("og-mm-") or channel.name.startswith("support-")):
        return await interaction.response.send_message("❌ This command can only be used inside a ticket channel.", ephemeral=True)

    await interaction.response.send_message("🔒 Collecting transcript and closing ticket in 5 seconds...")

    messages = []
    async for msg in channel.history(limit=200, oldest_first=True):
        timestamp = msg.created_at.strftime("%Y-%m-%d %H:%M")
        messages.append(f"[{timestamp}] {msg.author}: {msg.content}")
    transcript_text = "\n".join(messages) or "No messages recorded."
    transcript_file = discord.File(BytesIO(transcript_text.encode("utf-8")), filename=f"{channel.name}-transcript.txt")

    data = load_data()
    log_ch_id = data.get("close_log_channel")
    if log_ch_id:
        log_ch = interaction.guild.get_channel(log_ch_id)
        if log_ch:
            embed = discord.Embed(
                title="📁 Ticket Closed",
                description=f"**Ticket:** `{channel.name}`\n**Closed By:** {interaction.user.mention}\n**Reason:** {reason}",
                color=discord.Color.red(),
                timestamp=datetime.datetime.utcnow()
            )
            await log_ch.send(embed=embed, file=transcript_file)

    await asyncio.sleep(5)
    await channel.delete(reason=f"Ticket closed by {interaction.user}: {reason}")

@bot.tree.command(name="add", description="Add a user to the current ticket")
async def add_user(interaction: discord.Interaction, user: discord.Member):
    await interaction.channel.set_permissions(user, view_channel=True, send_messages=True, read_message_history=True)
    await interaction.response.send_message(f"✅ Added {user.mention} to the ticket.")

@bot.tree.command(name="remove", description="Remove a user from the current ticket")
async def remove_user(interaction: discord.Interaction, user: discord.Member):
    await interaction.channel.set_permissions(user, overwrite=None)
    await interaction.response.send_message(f"✅ Removed {user.mention} from the ticket.")

# ==========================================
# SLASH COMMANDS: FLOP SYSTEM
# ==========================================
class FlopRegisterModal(discord.ui.Modal, title="Register Flop Message"):
    message_text = discord.ui.TextInput(
        label="Enter the text shown in the /flop message",
        style=discord.TextStyle.paragraph,
        placeholder="Write the message that accompanies IMAGE001.png...",
        required=True
    )

    async def on_submit(self, interaction: discord.Interaction):
        data = load_data()
        data["flop_message"] = self.message_text.value
        save_data(data)
        await interaction.response.send_message("✅ Flop message text has been saved!", ephemeral=True)

@bot.tree.command(name="flopregister", description="Register the text message shown when /flop is used")
@app_commands.checks.has_permissions(manage_guild=True)
async def flopregister(interaction: discord.Interaction):
    await interaction.response.send_modal(FlopRegisterModal())

@bot.tree.command(name="flop", description="Send the registered flop notice & IMAGE001.png pinging a user")
async def flop(interaction: discord.Interaction, user: discord.Member):
    ensure_flop_image()
    data = load_data()
    msg_text = data.get("flop_message", "Please choose an option below:")
    
    file = discord.File(FLOP_IMAGE_FILE, filename="IMAGE001.png")
    embed = discord.Embed(
        description=f"{user.mention}\n\n{msg_text}",
        color=discord.Color.red()
    )
    embed.set_image(url="attachment://IMAGE001.png")

    await interaction.response.send_message(
        content=user.mention,
        embed=embed,
        file=file,
        view=FlopActionView(user)
    )

# ==========================================
# SLASH COMMANDS: VOUCH SYSTEM
# ==========================================
class VouchConfigView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=300)
        self.mm_role_id = None
        self.t1_role_id = None
        self.t2_role_id = None
        self.channel_id = None
        self.interval = 15

    @discord.ui.select(cls=discord.ui.RoleSelect, placeholder="1. Select Middleman Role", row=0)
    async def select_mm(self, interaction: discord.Interaction, select: discord.ui.RoleSelect):
        self.mm_role_id = select.values[0].id
        await interaction.response.send_message(f"✅ MM Role: {select.values[0].mention}", ephemeral=True)

    @discord.ui.select(cls=discord.ui.RoleSelect, placeholder="2. Select Trader 1 Role", row=1)
    async def select_t1(self, interaction: discord.Interaction, select: discord.ui.RoleSelect):
        self.t1_role_id = select.values[0].id
        await interaction.response.send_message(f"✅ Trader 1 Role: {select.values[0].mention}", ephemeral=True)

    @discord.ui.select(cls=discord.ui.RoleSelect, placeholder="3. Select Trader 2 Role", row=2)
    async def select_t2(self, interaction: discord.Interaction, select: discord.ui.RoleSelect):
        self.t2_role_id = select.values[0].id
        await interaction.response.send_message(f"✅ Trader 2 Role: {select.values[0].mention}", ephemeral=True)

    @discord.ui.select(cls=discord.ui.ChannelSelect, channel_types=[discord.ChannelType.text], placeholder="4. Select Vouch Channel", row=3)
    async def select_ch(self, interaction: discord.Interaction, select: discord.ui.ChannelSelect):
        self.channel_id = select.values[0].id
        await interaction.response.send_message(f"✅ Vouch Channel: {select.values[0].mention}", ephemeral=True)

    @discord.ui.select(
        placeholder="5. Select Duration Timing",
        options=[
            discord.SelectOption(label="10 Minutes", value="10"),
            discord.SelectOption(label="15 Minutes", value="15"),
            discord.SelectOption(label="20 Minutes", value="20"),
            discord.SelectOption(label="30 Minutes", value="30"),
        ],
        row=4
    )
    async def select_time(self, interaction: discord.Interaction, select: discord.ui.Select):
        self.interval = int(select.values[0])
        await interaction.response.send_message(f"✅ Interval set to **{self.interval} minutes**.", ephemeral=True)

class VouchDeployView(discord.ui.View):
    def __init__(self, cfg_view: VouchConfigView):
        super().__init__(timeout=300)
        self.cfg_view = cfg_view

    @discord.ui.button(label="🚀 Deploy Auto-Vouches", style=discord.ButtonStyle.success)
    async def deploy(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not all([self.cfg_view.mm_role_id, self.cfg_view.t1_role_id, self.cfg_view.t2_role_id, self.cfg_view.channel_id]):
            return await interaction.response.send_message("❌ Please select all 3 roles and the vouch channel first!", ephemeral=True)

        data = load_data()
        data["vouch_config"] = {
            "active": True,
            "mm_role": self.cfg_view.mm_role_id,
            "trader1_role": self.cfg_view.t1_role_id,
            "trader2_role": self.cfg_view.t2_role_id,
            "channel_id": self.cfg_view.channel_id,
            "interval_minutes": self.cfg_view.interval
        }
        save_data(data)
        await interaction.response.send_message(f"🚀 **Auto-Vouches Deployed!** Posting every `{self.cfg_view.interval}` minutes in <#{self.cfg_view.channel_id}>.", ephemeral=True)

    @discord.ui.button(label="🛑 Stop Auto-Vouches", style=discord.ButtonStyle.danger)
    async def stop_vouch(self, interaction: discord.Interaction, button: discord.ui.Button):
        data = load_data()
        data["vouch_config"]["active"] = False
        save_data(data)
        await interaction.response.send_message("🛑 Auto-vouches stopped.", ephemeral=True)

@bot.tree.command(name="vouchregister", description="Configure and deploy automated vouches with receipt images")
@app_commands.checks.has_permissions(administrator=True)
async def vouchregister(interaction: discord.Interaction):
    cfg_view = VouchConfigView()
    deploy_view = VouchDeployView(cfg_view)
    await interaction.response.send_message(
        "**Configure Auto-Vouch System:**\nSelect the roles, target channel, and interval below, then click **Deploy Auto-Vouches**:",
        view=cfg_view,
        ephemeral=True
    )
    await interaction.followup.send("Click below once all selections above are made:", view=deploy_view, ephemeral=True)

@bot.tree.command(name="setvouch", description="Set a user's vouch count and assign their Middleman title")
@app_commands.checks.has_permissions(administrator=True)
async def setvouch(interaction: discord.Interaction, user: discord.Member, count: int):
    data = load_data()
    data["vouches"][str(user.id)] = count
    save_data(data)
    title = get_vouch_title(count)
    embed = discord.Embed(
        title="🏆 Vouch Count Updated",
        description=f"**User:** {user.mention}\n**Vouches:** `{count}`\n**Earned Title:** **{title}**",
        color=discord.Color.gold()
    )
    embed.set_thumbnail(url=user.display_avatar.url)
    await interaction.response.send_message(embed=embed)

@bot.tree.command(name="vouches", description="Check how many vouches you or another user have")
async def vouches(interaction: discord.Interaction, user: discord.Member = None):
    target = user or interaction.user
    data = load_data()
    count = data["vouches"].get(str(target.id), 0)
    title = get_vouch_title(count)
    embed = discord.Embed(
        title=f"📊 {target.display_name}'s Vouch Stats",
        description=f"**Total Vouches:** `{count}`\n**Rank / Title:** **{title}**",
        color=discord.Color.green()
    )
    embed.set_thumbnail(url=target.display_avatar.url)
    await interaction.response.send_message(embed=embed)

# ==========================================
# SLASH COMMANDS: PROFILE & SAY (MAGNUM EMBED)
# ==========================================
@bot.tree.command(name="profile", description="Show your server & Discord profile with roles and join dates")
async def show_profile(interaction: discord.Interaction, user: discord.Member = None):
    target = user or interaction.user
    roles = [r.mention for r in reversed(target.roles) if r.name != "@everyone"]
    roles_str = ", ".join(roles) if roles else "None"
    data = load_data()
    v_count = data["vouches"].get(str(target.id), 0)

    embed = discord.Embed(
        title=f"👤 Profile: {target.display_name}",
        color=target.color if target.color != discord.Color.default() else discord.Color.blurple(),
        timestamp=datetime.datetime.utcnow()
    )
    embed.set_thumbnail(url=target.display_avatar.url)
    embed.add_field(name="Username", value=f"{target} (`{target.id}`)", inline=False)
    embed.add_field(name="Joined Discord", value=f"<t:{int(target.created_at.timestamp())}:F>", inline=True)
    embed.add_field(name="Joined Server", value=f"<t:{int(target.joined_at.timestamp())}:F>" if target.joined_at else "Unknown", inline=True)
    embed.add_field(name="Middleman Title", value=f"{get_vouch_title(v_count)} (`{v_count}` vouches)", inline=False)
    embed.add_field(name=f"Roles ({len(roles)})", value=roles_str[:1024], inline=False)
    await interaction.response.send_message(embed=embed)

@bot.tree.command(name="say", description="Send a Magnum-styled announcement embed with the server icon")
@app_commands.describe(message="The message content to display inside the Magnum embed")
@app_commands.checks.has_permissions(manage_messages=True)
async def say_magnum(interaction: discord.Interaction, message: str):
    embed = discord.Embed(
        title=f"📢 {interaction.guild.name} Announcement",
        description=message,
        color=discord.Color.dark_gold(),
        timestamp=datetime.datetime.utcnow()
    )
    if interaction.guild.icon:
        embed.set_thumbnail(url=interaction.guild.icon.url)
        embed.set_footer(text=f"{interaction.guild.name} • Official Magnum Broadcast", icon_url=interaction.guild.icon.url)
    else:
        embed.set_footer(text=f"{interaction.guild.name} • Official Magnum Broadcast")

    await interaction.response.send_message("✅ Broadcast sent!", ephemeral=True)
    await interaction.channel.send(embed=embed)

# ==========================================
# SLASH COMMANDS: MODERATION (ALL LOGGED TO 1581717675858464939)
# ==========================================
@bot.tree.command(name="warn", description="Warn a member")
@app_commands.checks.has_permissions(moderate_members=True)
async def warn(interaction: discord.Interaction, user: discord.Member, reason: str):
    data = load_data()
    uid = str(user.id)
    data["warnings"].setdefault(uid, []).append({
        "reason": reason,
        "mod": str(interaction.user),
        "time": datetime.datetime.utcnow().strftime("%Y-%m-%d %H:%M UTC")
    })
    save_data(data)
    total = len(data["warnings"][uid])

    await interaction.response.send_message(f"⚠️ {user.mention} has been warned (**Warning #{total}**). Reason: {reason}")
    await log_mod_action(
        interaction.guild,
        "⚠️ Member Warned",
        f"**User:** {user.mention} (`{user.id}`)\n**Moderator:** {interaction.user.mention}\n**Reason:** {reason}\n**Total Warnings:** {total}",
        discord.Color.yellow()
    )

@bot.tree.command(name="unwarn", description="Remove a warning from a member by warning number")
@app_commands.checks.has_permissions(moderate_members=True)
async def unwarn(interaction: discord.Interaction, user: discord.Member, warning_number: int = 1):
    data = load_data()
    uid = str(user.id)
    user_warns = data["warnings"].get(uid, [])
    if not user_warns or warning_number < 1 or warning_number > len(user_warns):
        return await interaction.response.send_message("❌ Invalid warning number or user has no warnings.", ephemeral=True)

    removed = user_warns.pop(warning_number - 1)
    save_data(data)
    await interaction.response.send_message(f"✅ Removed warning #{warning_number} from {user.mention}.")
    await log_mod_action(
        interaction.guild,
        "✅ Warning Removed (Unwarn)",
        f"**User:** {user.mention} (`{user.id}`)\n**Moderator:** {interaction.user.mention}\n**Removed Reason:** {removed['reason']}",
        discord.Color.green()
    )

@bot.tree.command(name="warnings", description="List all warnings for a member")
async def list_warnings(interaction: discord.Interaction, user: discord.Member):
    data = load_data()
    user_warns = data["warnings"].get(str(user.id), [])
    if not user_warns:
        return await interaction.response.send_message(f"✅ {user.mention} has **0 warnings**.")

    desc = "\n".join([f"**#{i+1}** — {w['reason']} *(by {w['mod']} on {w['time']})*" for i, w in enumerate(user_warns)])
    embed = discord.Embed(title=f"⚠️ Warnings for {user.display_name}", description=desc, color=discord.Color.orange())
    await interaction.response.send_message(embed=embed)

@bot.tree.command(name="promo", description="Promote a user by assigning a role")
@app_commands.checks.has_permissions(manage_roles=True)
async def promo(interaction: discord.Interaction, user: discord.Member, role: discord.Role, reason: str = "Staff Promotion"):
    await user.add_roles(role, reason=reason)
    await interaction.response.send_message(f"🎉 Promoted {user.mention} to {role.mention}!")
    await log_mod_action(
        interaction.guild,
        "📈 Member Promoted",
        f"**User:** {user.mention}\n**Role Added:** {role.mention}\n**By:** {interaction.user.mention}\n**Reason:** {reason}",
        discord.Color.green()
    )

@bot.tree.command(name="demo", description="Demote a user by removing a role")
@app_commands.checks.has_permissions(manage_roles=True)
async def demo(interaction: discord.Interaction, user: discord.Member, role: discord.Role, reason: str = "Staff Demotion"):
    await user.remove_roles(role, reason=reason)
    await interaction.response.send_message(f"📉 Demoted {user.mention} (removed {role.mention}).")
    await log_mod_action(
        interaction.guild,
        "📉 Member Demoted",
        f"**User:** {user.mention}\n**Role Removed:** {role.mention}\n**By:** {interaction.user.mention}\n**Reason:** {reason}",
        discord.Color.orange()
    )

@bot.tree.command(name="ban", description="Ban a member from the server")
@app_commands.checks.has_permissions(ban_members=True)
async def ban_cmd(interaction: discord.Interaction, user: discord.Member, reason: str = "No reason provided"):
    await user.ban(reason=reason)
    await interaction.response.send_message(f"🔨 Banned {user.mention}. Reason: {reason}")
    await log_mod_action(
        interaction.guild,
        "🔨 Member Banned",
        f"**User:** {user} (`{user.id}`)\n**Moderator:** {interaction.user.mention}\n**Reason:** {reason}",
        discord.Color.red()
    )

@bot.tree.command(name="unban", description="Unban a user by their User ID")
@app_commands.checks.has_permissions(ban_members=True)
async def unban_cmd(interaction: discord.Interaction, user_id: str, reason: str = "Appeal accepted"):
    user = await bot.fetch_user(int(user_id))
    await interaction.guild.unban(user, reason=reason)
    await interaction.response.send_message(f"🔓 Unbanned **{user}** (`{user.id}`).")
    await log_mod_action(
        interaction.guild,
        "🔓 Member Unbanned",
        f"**User:** {user} (`{user.id}`)\n**Moderator:** {interaction.user.mention}\n**Reason:** {reason}",
        discord.Color.green()
    )

@bot.tree.command(name="kick", description="Kick a member from the server")
@app_commands.checks.has_permissions(kick_members=True)
async def kick_cmd(interaction: discord.Interaction, user: discord.Member, reason: str = "No reason provided"):
    await user.kick(reason=reason)
    await interaction.response.send_message(f"👢 Kicked {user.mention}. Reason: {reason}")
    await log_mod_action(
        interaction.guild,
        "👢 Member Kicked",
        f"**User:** {user} (`{user.id}`)\n**Moderator:** {interaction.user.mention}\n**Reason:** {reason}",
        discord.Color.orange()
    )

@bot.tree.command(name="mute", description="Timeout/Mute a member for a specified number of minutes")
@app_commands.checks.has_permissions(moderate_members=True)
async def mute_cmd(interaction: discord.Interaction, user: discord.Member, minutes: int, reason: str = "Muted by staff"):
    duration = datetime.timedelta(minutes=minutes)
    await user.timeout(duration, reason=reason)
    await interaction.response.send_message(f"🔇 Muted {user.mention} for **{minutes} minutes**. Reason: {reason}")
    await log_mod_action(
        interaction.guild,
        "🔇 Member Muted",
        f"**User:** {user.mention} (`{user.id}`)\n**Duration:** {minutes} minutes\n**Moderator:** {interaction.user.mention}\n**Reason:** {reason}",
        discord.Color.dark_gray()
    )

@bot.tree.command(name="unmute", description="Remove timeout/mute from a member")
@app_commands.checks.has_permissions(moderate_members=True)
async def unmute_cmd(interaction: discord.Interaction, user: discord.Member):
    await user.timeout(None)
    await interaction.response.send_message(f"🔊 Unmuted {user.mention}.")
    await log_mod_action(
        interaction.guild,
        "🔊 Member Unmuted",
        f"**User:** {user.mention} (`{user.id}`)\n**Moderator:** {interaction.user.mention}",
        discord.Color.green()
    )

@bot.tree.command(name="purge", description="Delete a number of recent messages in the channel")
@app_commands.checks.has_permissions(manage_messages=True)
async def purge_cmd(interaction: discord.Interaction, amount: int):
    await interaction.response.defer(ephemeral=True)
    deleted = await interaction.channel.purge(limit=amount)
    await interaction.followup.send(f"🧹 Deleted **{len(deleted)}** messages.", ephemeral=True)
    await log_mod_action(
        interaction.guild,
        "🧹 Messages Purged",
        f"**Channel:** {interaction.channel.mention}\n**Amount:** {len(deleted)}\n**Moderator:** {interaction.user.mention}",
        discord.Color.blue()
    )

@bot.tree.command(name="lock", description="Lock the current channel for @everyone")
@app_commands.checks.has_permissions(manage_channels=True)
async def lock_cmd(interaction: discord.Interaction):
    await interaction.channel.set_permissions(interaction.guild.default_role, send_messages=False)
    await interaction.response.send_message("🔒 Channel locked.")
    await log_mod_action(interaction.guild, "🔒 Channel Locked", f"**Channel:** {interaction.channel.mention}\n**By:** {interaction.user.mention}")

@bot.tree.command(name="unlock", description="Unlock the current channel for @everyone")
@app_commands.checks.has_permissions(manage_channels=True)
async def unlock_cmd(interaction: discord.Interaction):
    await interaction.channel.set_permissions(interaction.guild.default_role, send_messages=True)
    await interaction.response.send_message("🔓 Channel unlocked.")
    await log_mod_action(interaction.guild, "🔓 Channel Unlocked", f"**Channel:** {interaction.channel.mention}\n**By:** {interaction.user.mention}")

if __name__ == "__main__":
    if not TOKEN:
        raise RuntimeError("DISCORD_TOKEN environment variable not found!")
    bot.run(TOKEN)
