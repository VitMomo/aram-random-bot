import asyncio
from collections import deque
from dataclasses import dataclass
import os
import random
import shutil
import time
from typing import Optional

import discord
from discord import app_commands
from dotenv import load_dotenv
import yt_dlp

try:
    import imageio_ffmpeg
except ImportError:
    imageio_ffmpeg = None

load_dotenv()

# ============================================================================
# 1. CHỨC NĂNG CHIA ĐỘI & LƯU TẠM NGƯỜI NGOÀI DISCORD (ARAM)
# ============================================================================

TEMP_EXTRA_PLAYERS: dict[int, list[str]] = {}


def get_scope_id(interaction: discord.Interaction) -> int:
    return interaction.guild_id or interaction.channel_id or 0


def split_names(raw_text: Optional[str]) -> list[str]:
    if not raw_text or not raw_text.strip():
        return []
    normalized = raw_text.replace("\n", ",").replace(";", ",")
    return [name.strip() for name in normalized.split(",") if name.strip()]


def add_temp_players(scope_id: int, names: list[str]) -> list[str]:
    current = TEMP_EXTRA_PLAYERS.setdefault(scope_id, [])
    existing_lower = {p.lower() for p in current}
    added: list[str] = []
    for name in names:
        if name.lower() not in existing_lower:
            current.append(name)
            existing_lower.add(name.lower())
            added.append(name)
    return added


def remove_temp_players(scope_id: int, names: Optional[list[str]] = None) -> tuple[list[str], list[str]]:
    current = TEMP_EXTRA_PLAYERS.get(scope_id, [])
    if not names:
        removed = current[:]
        TEMP_EXTRA_PLAYERS.pop(scope_id, None)
        return removed, []

    to_remove = {n.lower() for n in names}
    removed = [p for p in current if p.lower() in to_remove]
    remaining = [p for p in current if p.lower() not in to_remove]
    if remaining:
        TEMP_EXTRA_PLAYERS[scope_id] = remaining
    else:
        TEMP_EXTRA_PLAYERS.pop(scope_id, None)
    return removed, remaining


def get_temp_players(scope_id: int) -> list[str]:
    return TEMP_EXTRA_PLAYERS.get(scope_id, [])[:]


def parse_players(
    interaction: discord.Interaction,
    danh_sach: Optional[str],
    kenh_voice: Optional[discord.VoiceChannel],
    them_nguoi: Optional[str] = None,
    bo_qua: Optional[str] = None,
) -> tuple[list[str], str, list[str]]:
    scope_id = get_scope_id(interaction)
    sources: list[str] = []

    new_extras = split_names(them_nguoi)
    if new_extras:
        add_temp_players(scope_id, new_extras)

    saved_extras = get_temp_players(scope_id)

    if danh_sach and danh_sach.strip():
        players = split_names(danh_sach)
        sources.append("Danh sách nhập tay")
        extras_to_merge = new_extras
    else:
        target_vc = kenh_voice
        if target_vc is None and isinstance(interaction.user, discord.Member):
            if interaction.user.voice and isinstance(interaction.user.voice.channel, discord.VoiceChannel):
                target_vc = interaction.user.voice.channel

        if target_vc is not None:
            players = [m.display_name for m in target_vc.members if not m.bot]
            sources.append(f"Kênh Voice: {target_vc.name}")
        else:
            players = []
        extras_to_merge = saved_extras

    if extras_to_merge:
        existing_lower = {p.lower() for p in players}
        added_count = 0
        for p in extras_to_merge:
            if p.lower() not in existing_lower:
                players.append(p)
                existing_lower.add(p.lower())
                added_count += 1
        if added_count > 0:
            sources.append(f"+{added_count} người ngoài")

    if bo_qua and bo_qua.strip():
        excluded = {x.lower() for x in split_names(bo_qua)}
        players = [p for p in players if p.lower() not in excluded]

    source_label = " • ".join(sources) if sources else ""
    return players, source_label, saved_extras


def build_teams_embed(
    team_blue: list[str],
    team_red: list[str],
    source_label: str,
    saved_extras: Optional[list[str]] = None,
) -> discord.Embed:
    desc = f"Nguồn: **{source_label}** • Tổng: **{len(team_blue) + len(team_red)}** người chơi"
    if saved_extras:
        desc += f"\n📌 Người ngoài đang lưu tạm: **{', '.join(saved_extras)}**"

    embed = discord.Embed(
        title="⚔️ Chia Đội Ngẫu Nhiên",
        description=desc,
        color=discord.Color.from_rgb(10, 200, 185),
    )
    blue_lines = [f"`{i}.` **{p}**" for i, p in enumerate(team_blue, 1)]
    red_lines = [f"`{i}.` **{p}**" for i, p in enumerate(team_red, 1)]

    embed.add_field(
        name=f"🔵 Đội Xanh ({len(team_blue)})",
        value="\n".join(blue_lines) or "*(Trống)*",
        inline=True,
    )
    embed.add_field(
        name=f"🔴 Đội Đỏ ({len(team_red)})",
        value="\n".join(red_lines) or "*(Trống)*",
        inline=True,
    )
    embed.set_footer(text="Dùng /them_nguoi hoặc /xoa_nguoi để sửa danh sách người ngoài tạm thời")
    return embed


def build_player_pick_embed(
    chosen: list[str],
    total: int,
    source_label: str,
    saved_extras: Optional[list[str]] = None,
) -> discord.Embed:
    if len(chosen) == 1:
        desc = f"🏆 Người được chọn là: **{chosen[0]}**"
    else:
        desc = "\n".join(f"`{i}.` **{p}**" for i, p in enumerate(chosen, 1))
    if saved_extras:
        desc += f"\n\n📌 Người ngoài đang lưu tạm: **{', '.join(saved_extras)}**"

    embed = discord.Embed(
        title="🎯 Random Người Chơi",
        description=desc,
        color=discord.Color.purple(),
    )
    embed.set_footer(text=f"{source_label} • Tổng {total} người tham gia")
    return embed


class TeamResultView(discord.ui.View):
    def __init__(self, players: list[str], source_label: str, scope_id: int) -> None:
        super().__init__(timeout=600)
        self.players = players
        self.source_label = source_label
        self.scope_id = scope_id

    @discord.ui.button(label="Chia lại đội", style=discord.ButtonStyle.primary, emoji="🔄")
    async def reshuffle_teams(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        shuffled = self.players[:]
        random.shuffle(shuffled)
        mid = (len(shuffled) + 1) // 2
        saved = get_temp_players(self.scope_id)
        embed = build_teams_embed(shuffled[:mid], shuffled[mid:], self.source_label, saved)
        await interaction.response.edit_message(embed=embed, view=self)

    @discord.ui.button(label="Xóa DS người ngoài", style=discord.ButtonStyle.danger, emoji="🗑️")
    async def clear_extras(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        removed, _ = remove_temp_players(self.scope_id)
        if removed:
            await interaction.response.send_message(
                f"🗑️ Đã xóa danh sách người ngoài tạm thời (**{', '.join(removed)}**).",
                ephemeral=True,
            )
        else:
            await interaction.response.send_message(
                "ℹ️ Hiện không có người ngoài nào đang được lưu tạm.",
                ephemeral=True,
            )


class PlayerPickView(discord.ui.View):
    def __init__(self, players: list[str], count: int, source_label: str, scope_id: int) -> None:
        super().__init__(timeout=600)
        self.players = players
        self.count = count
        self.source_label = source_label
        self.scope_id = scope_id

    @discord.ui.button(label="Bốc thăm lại", style=discord.ButtonStyle.primary, emoji="🎲")
    async def repick(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        chosen = random.sample(self.players, min(self.count, len(self.players)))
        saved = get_temp_players(self.scope_id)
        embed = build_player_pick_embed(chosen, len(self.players), self.source_label, saved)
        await interaction.response.edit_message(embed=embed, view=self)


# ============================================================================
# 2. CHỨC NĂNG PHÁT NHẠC MƯỢT, ÂM THANH RÕ TRONG KÊNH THOẠI
# ============================================================================

FFMPEG_BEFORE_OPTIONS = "-reconnect 1 -reconnect_streamed 1 -reconnect_delay_max 5 -nostdin"
FFMPEG_OPTIONS = "-vn"

YTDL_OPTIONS = {
    "format": "bestaudio[ext=webm]/bestaudio/best",
    "noplaylist": True,
    "quiet": True,
    "no_warnings": True,
    "default_search": "ytsearch1",
    "source_address": "0.0.0.0",
    "extract_flat": False,
    "nocheckcertificate": True,
}


def get_ffmpeg_executable() -> str:
    system_ffmpeg = shutil.which("ffmpeg")
    if system_ffmpeg:
        return system_ffmpeg
    if imageio_ffmpeg is not None:
        return imageio_ffmpeg.get_ffmpeg_exe()
    return "ffmpeg"


def format_duration(seconds: Optional[int]) -> str:
    if not seconds or seconds <= 0:
        return "Live / Không rõ"
    mins, secs = divmod(int(seconds), 60)
    hours, mins = divmod(mins, 60)
    if hours > 0:
        return f"{hours}:{mins:02d}:{secs:02d}"
    return f"{mins}:{secs:02d}"


@dataclass
class Track:
    title: str
    webpage_url: str
    stream_url: str
    duration: Optional[int]
    thumbnail: Optional[str]
    requester: str
    extracted_at: float


def extract_track_sync(query: str, requester: str) -> Track:
    with yt_dlp.YoutubeDL(YTDL_OPTIONS) as ydl:
        info = ydl.extract_info(query, download=False)
        if not info:
            raise RuntimeError("Không tìm thấy bài hát phù hợp.")
        if "entries" in info:
            entries = [e for e in info["entries"] if e]
            if not entries:
                raise RuntimeError("Không tìm thấy bài hát phù hợp.")
            info = entries[0]

        stream_url = info.get("url")
        if not stream_url:
            raise RuntimeError("Không lấy được luồng âm thanh cho bài hát này.")

        return Track(
            title=info.get("title") or "Không rõ tên bài hát",
            webpage_url=info.get("webpage_url") or query,
            stream_url=stream_url,
            duration=info.get("duration"),
            thumbnail=info.get("thumbnail"),
            requester=requester,
            extracted_at=time.time(),
        )


def build_now_playing_embed(track: Track, volume: float, queue_len: int) -> discord.Embed:
    embed = discord.Embed(
        title="🎵 Đang phát nhạc",
        description=f"**[{track.title}]({track.webpage_url})**",
        color=discord.Color.from_rgb(29, 185, 84),
    )
    embed.add_field(name="⏱️ Thời lượng", value=format_duration(track.duration), inline=True)
    embed.add_field(name="🔊 Âm lượng", value=f"{int(round(volume * 100))}%", inline=True)
    embed.add_field(name="📜 Hàng đợi", value=f"{queue_len} bài", inline=True)
    if track.thumbnail:
        embed.set_thumbnail(url=track.thumbnail)
    embed.set_footer(text=f"Yêu cầu bởi: {track.requester}")
    return embed


class MusicControlView(discord.ui.View):
    def __init__(self, guild_id: int) -> None:
        super().__init__(timeout=1800)
        self.guild_id = guild_id

    @discord.ui.button(label="Dừng / Tiếp", style=discord.ButtonStyle.secondary, emoji="⏯️")
    async def toggle_pause(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        vc = interaction.guild.voice_client if interaction.guild else None
        if not vc:
            await interaction.response.send_message("❌ Bot hiện không phát nhạc.", ephemeral=True)
            return
        if vc.is_playing():
            vc.pause()
            await interaction.response.send_message("⏸️ Đã tạm dừng nhạc.", ephemeral=True)
        elif vc.is_paused():
            vc.resume()
            await interaction.response.send_message("▶️ Đã phát tiếp nhạc.", ephemeral=True)
        else:
            await interaction.response.send_message("ℹ️ Hiện không có bài nào đang phát.", ephemeral=True)

    @discord.ui.button(label="Qua bài", style=discord.ButtonStyle.primary, emoji="⏭️")
    async def skip_track(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        vc = interaction.guild.voice_client if interaction.guild else None
        if vc and (vc.is_playing() or vc.is_paused()):
            vc.stop()
            await interaction.response.send_message("⏭️ Đã chuyển sang bài tiếp theo!")
        else:
            await interaction.response.send_message("❌ Không có bài nào để chuyển.", ephemeral=True)

    @discord.ui.button(label="Tắt nhạc", style=discord.ButtonStyle.danger, emoji="⏹️")
    async def stop_music(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        player = MUSIC_PLAYERS.get(self.guild_id)
        if player:
            await player.stop_and_disconnect()
        elif interaction.guild and interaction.guild.voice_client:
            await interaction.guild.voice_client.disconnect(force=True)
        await interaction.response.send_message("⏹️ Đã dừng nhạc và rời kênh thoại.")


class GuildMusicPlayer:
    def __init__(self, guild: discord.Guild, loop: asyncio.AbstractEventLoop) -> None:
        self.guild = guild
        self.loop = loop
        self.queue: deque[Track] = deque()
        self.current: Optional[Track] = None
        self.volume: float = 0.70
        self.text_channel: Optional[discord.abc.Messageable] = None
        self._lock = asyncio.Lock()
        self._idle_task: Optional[asyncio.Task] = None

    def _cancel_idle_disconnect(self) -> None:
        if self._idle_task and not self._idle_task.done():
            self._idle_task.cancel()
        self._idle_task = None

    def _schedule_idle_disconnect(self) -> None:
        self._cancel_idle_disconnect()

        async def _disconnect_later() -> None:
            try:
                await asyncio.sleep(180)
                vc = self.guild.voice_client
                if vc and not vc.is_playing() and not vc.is_paused() and not self.queue:
                    await vc.disconnect(force=False)
            except asyncio.CancelledError:
                pass

        self._idle_task = self.loop.create_task(_disconnect_later())

    async def play_next(self) -> None:
        async with self._lock:
            vc = self.guild.voice_client
            if not vc or not vc.is_connected():
                self.current = None
                return

            if vc.is_playing() or vc.is_paused():
                return

            if not self.queue:
                self.current = None
                self._schedule_idle_disconnect()
                return

            self._cancel_idle_disconnect()
            track = self.queue.popleft()

            # Làm mới link stream nếu bài đã nằm trong hàng đợi hơn 30 phút (tránh hết hạn URL)
            if (time.time() - track.extracted_at) > 1800:
                try:
                    track = await asyncio.to_thread(extract_track_sync, track.webpage_url, track.requester)
                except Exception as exc:
                    if self.text_channel:
                        await self.text_channel.send(f"⚠️ Bỏ qua **{track.title}** do lỗi tải lại link: `{exc}`")
                    self.loop.create_task(self.play_next())
                    return

            self.current = track
            ffmpeg_exe = get_ffmpeg_executable()
            raw_source = discord.FFmpegPCMAudio(
                track.stream_url,
                executable=ffmpeg_exe,
                before_options=FFMPEG_BEFORE_OPTIONS,
                options=FFMPEG_OPTIONS,
            )
            audio_source = discord.PCMVolumeTransformer(raw_source, volume=self.volume)

            def _after_play(error: Optional[Exception]) -> None:
                if error:
                    print(f"[Music Error] {error}")
                asyncio.run_coroutine_threadsafe(self.play_next(), self.loop)

            vc.play(audio_source, after=_after_play)

            if self.text_channel:
                embed = build_now_playing_embed(track, self.volume, len(self.queue))
                view = MusicControlView(self.guild.id)
                try:
                    await self.text_channel.send(embed=embed, view=view)
                except Exception:
                    pass

    def set_volume(self, new_volume: float) -> None:
        self.volume = max(0.1, min(1.5, new_volume))
        vc = self.guild.voice_client
        if vc and isinstance(vc.source, discord.PCMVolumeTransformer):
            vc.source.volume = self.volume

    async def stop_and_disconnect(self) -> None:
        self._cancel_idle_disconnect()
        self.queue.clear()
        self.current = None
        vc = self.guild.voice_client
        if vc:
            if vc.is_playing() or vc.is_paused():
                vc.stop()
            await vc.disconnect(force=True)


MUSIC_PLAYERS: dict[int, GuildMusicPlayer] = {}


def get_music_player(guild: discord.Guild, loop: asyncio.AbstractEventLoop) -> GuildMusicPlayer:
    player = MUSIC_PLAYERS.get(guild.id)
    if player is None:
        player = GuildMusicPlayer(guild, loop)
        MUSIC_PLAYERS[guild.id] = player
    return player


# ============================================================================
# 3. MINI-GAME OẲN TÙ TÌ 1v1 (/oantuti)
# ============================================================================

RPS_CHOICES = {
    "bua": ("✊", "Búa"),
    "bao": ("✋", "Bao"),
    "keo": ("✌️", "Kéo"),
}

RPS_BEATS = {
    "bua": "keo",
    "keo": "bao",
    "bao": "bua",
}


def judge_rps(c1: str, c2: str) -> int:
    """Trả về 0 nếu hòa, 1 nếu người 1 thắng, 2 nếu người 2 thắng."""
    if c1 == c2:
        return 0
    return 1 if RPS_BEATS[c1] == c2 else 2


class RPSRematchView(discord.ui.View):
    def __init__(
        self,
        p1: discord.abc.User,
        p2: Optional[discord.abc.User],
        keo: Optional[str],
    ) -> None:
        super().__init__(timeout=300)
        self.p1 = p1
        self.p2 = p2
        self.keo = keo

    @discord.ui.button(label="Tái đấu", style=discord.ButtonStyle.primary, emoji="🔄")
    async def rematch(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        allowed_ids = {self.p1.id}
        if self.p2 is not None:
            allowed_ids.add(self.p2.id)
        if interaction.user.id not in allowed_ids:
            await interaction.response.send_message("❌ Chỉ 2 người trong kèo mới bấm tái đấu được!", ephemeral=True)
            return

        new_view = RPSGameView(self.p1, self.p2, self.keo)
        embed = new_view.build_waiting_embed()
        await interaction.response.send_message(embed=embed, view=new_view)


class RPSGameView(discord.ui.View):
    def __init__(
        self,
        p1: discord.abc.User,
        p2: Optional[discord.abc.User],
        keo: Optional[str],
    ) -> None:
        super().__init__(timeout=120)
        self.p1 = p1
        self.p2 = p2  # None nghĩa là đấu với Bot
        self.keo = keo.strip() if keo and keo.strip() else None
        self.picks: dict[int, str] = {}
        self.finished = False

    def build_waiting_embed(self) -> discord.Embed:
        p1_status = "✅ Đã chọn" if self.p1.id in self.picks else "⏳ Đang suy nghĩ..."
        if self.p2 is None:
            p2_name = "🤖 Bot"
            p2_status = "✅ Đã sẵn sàng"
        else:
            p2_name = self.p2.display_name
            p2_status = "✅ Đã chọn" if self.p2.id in self.picks else "⏳ Đang suy nghĩ..."

        desc_lines = []
        if self.keo:
            desc_lines.append(f"🎯 **Kèo cược:** {self.keo}\n")
        desc_lines.append(f"• **{self.p1.display_name}:** {p1_status}")
        desc_lines.append(f"• **{p2_name}:** {p2_status}")

        embed = discord.Embed(
            title="✊✋✌️ Oẳn Tù Tì 1v1",
            description="\n".join(desc_lines),
            color=discord.Color.orange(),
        )
        embed.set_footer(text="Lựa chọn của bạn sẽ được giữ bí mật cho đến khi cả 2 bấm xong!")
        return embed

    def build_result_embed(self, c1: str, c2: str) -> discord.Embed:
        e1, n1 = RPS_CHOICES[c1]
        e2, n2 = RPS_CHOICES[c2]
        p2_name = "🤖 Bot" if self.p2 is None else self.p2.display_name
        outcome = judge_rps(c1, c2)

        if outcome == 0:
            headline = "🤝 **HÒA NHAU!** Bấm tái đấu phân thắng bại nào!"
            color = discord.Color.light_grey()
        elif outcome == 1:
            headline = f"🏆 **{self.p1.display_name} CHIẾN THẮNG!**"
            color = discord.Color.green()
        else:
            headline = f"🏆 **{p2_name} CHIẾN THẮNG!**"
            color = discord.Color.red() if self.p2 is None else discord.Color.green()

        lines = []
        if self.keo:
            lines.append(f"🎯 **Kèo cược:** {self.keo}\n")
        lines.append(f"• **{self.p1.display_name}** ra: {e1} **{n1}**")
        lines.append(f"• **{p2_name}** ra: {e2} **{n2}**")
        lines.append(f"\n{headline}")

        return discord.Embed(
            title="✊✋✌️ Kết Quả Oẳn Tù Tì",
            description="\n".join(lines),
            color=color,
        )

    async def _handle_pick(self, interaction: discord.Interaction, choice: str) -> None:
        if self.finished:
            await interaction.response.send_message("ℹ️ Ván này đã kết thúc rồi!", ephemeral=True)
            return

        uid = interaction.user.id
        allowed_ids = {self.p1.id} if self.p2 is None else {self.p1.id, self.p2.id}
        if uid not in allowed_ids:
            await interaction.response.send_message("❌ Bạn không phải người chơi trong ván này!", ephemeral=True)
            return

        if uid in self.picks:
            e, n = RPS_CHOICES[self.picks[uid]]
            await interaction.response.send_message(
                f"🔒 Bạn đã khóa lựa chọn {e} **{n}** rồi, đang chờ đối thủ!",
                ephemeral=True,
            )
            return

        self.picks[uid] = choice
        emoji, label = RPS_CHOICES[choice]

        # Đấu với Bot: công bố kết quả ngay
        if self.p2 is None:
            self.finished = True
            bot_choice = random.choice(list(RPS_CHOICES.keys()))
            result_embed = self.build_result_embed(choice, bot_choice)
            rematch_view = RPSRematchView(self.p1, None, self.keo)
            await interaction.response.edit_message(embed=result_embed, view=rematch_view)
            self.stop()
            return

        # Đấu 1v1 giữa 2 người
        if len(self.picks) < 2:
            await interaction.response.send_message(
                f"🔒 Bạn đã chọn bí mật: {emoji} **{label}**. Đang chờ đối thủ chọn!",
                ephemeral=True,
            )
            if interaction.message:
                await interaction.message.edit(embed=self.build_waiting_embed(), view=self)
            return

        # Cả 2 người đã chọn xong -> lật bài!
        self.finished = True
        c1 = self.picks[self.p1.id]
        c2 = self.picks[self.p2.id]
        result_embed = self.build_result_embed(c1, c2)
        rematch_view = RPSRematchView(self.p1, self.p2, self.keo)
        await interaction.response.edit_message(embed=result_embed, view=rematch_view)
        self.stop()

    @discord.ui.button(label="Búa", style=discord.ButtonStyle.secondary, emoji="✊")
    async def pick_rock(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        await self._handle_pick(interaction, "bua")

    @discord.ui.button(label="Bao", style=discord.ButtonStyle.secondary, emoji="✋")
    async def pick_paper(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        await self._handle_pick(interaction, "bao")

    @discord.ui.button(label="Kéo", style=discord.ButtonStyle.secondary, emoji="✌️")
    async def pick_scissors(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        await self._handle_pick(interaction, "keo")


# ============================================================================
# 4. KHỞI TẠO BOT & ĐĂNG KÝ CÁC LỆNH SLASH
# ============================================================================


class ArambotClient(discord.Client):
    def __init__(self) -> None:
        intents = discord.Intents.default()
        super().__init__(intents=intents)
        self.tree = app_commands.CommandTree(self)

    async def setup_hook(self) -> None:
        synced = await self.tree.sync()
        print(f"[Discord] Đã đồng bộ {len(synced)} lệnh slash.")
        print(f"[Music] FFmpeg: {get_ffmpeg_executable()}")

    async def on_ready(self) -> None:
        print(f"[Bot Online] Đã đăng nhập với tên: {self.user} (ID: {self.user.id})")
        await self.change_presence(
            activity=discord.Game(name="ARAM • /chia_doi & /nhac")
        )


bot = ArambotClient()


# --- LỆNH CHIA ĐỘI / RANDOM NGƯỜI ---


@bot.tree.command(name="chia_doi", description="Chia 2 đội Xanh/Đỏ từ kênh Voice + người ngoài đã lưu tạm")
@app_commands.describe(
    them_nguoi="Thêm người KHÔNG có trong Discord (tự lưu tạm cho các lần sau, cách nhau dấu phẩy)",
    bo_qua="Tên người muốn tạm bỏ qua trong lần chia này (cách nhau dấu phẩy)",
    danh_sach="Nhập toàn bộ tên thủ công nếu KHÔNG muốn lấy từ kênh Voice (cách nhau dấu phẩy)",
    kenh_voice="Chọn một kênh Voice cụ thể (tùy chọn)",
)
async def chia_doi(
    interaction: discord.Interaction,
    them_nguoi: Optional[str] = None,
    bo_qua: Optional[str] = None,
    danh_sach: Optional[str] = None,
    kenh_voice: Optional[discord.VoiceChannel] = None,
) -> None:
    players, source_label, saved_extras = parse_players(interaction, danh_sach, kenh_voice, them_nguoi, bo_qua)
    if len(players) < 2:
        await interaction.response.send_message(
            "❌ Cần ít nhất **2 người chơi**!\n"
            "• Vào một **kênh Voice** rồi gõ `/chia_doi` (dùng thêm `them_nguoi` hoặc `/them_nguoi` để lưu tạm người ngoài Discord), HOẶC\n"
            "• Nhập thủ công: `/chia_doi danh_sach: Minh, Hùng, Nam, Linh`",
            ephemeral=True,
        )
        return

    shuffled = players[:]
    random.shuffle(shuffled)
    mid = (len(shuffled) + 1) // 2
    embed = build_teams_embed(shuffled[:mid], shuffled[mid:], source_label, saved_extras)
    view = TeamResultView(players, source_label, get_scope_id(interaction))
    await interaction.response.send_message(embed=embed, view=view)


@bot.tree.command(name="random_nguoi", description="Bốc thăm ngẫu nhiên 1 hoặc nhiều người chơi (Voice + người ngoài đã lưu tạm)")
@app_commands.describe(
    so_luong="Số người muốn bốc thăm (mặc định: 1)",
    them_nguoi="Thêm người KHÔNG có trong Discord (tự lưu tạm cho các lần sau, cách nhau dấu phẩy)",
    bo_qua="Tên người muốn tạm bỏ qua trong lần bốc này (cách nhau dấu phẩy)",
    danh_sach="Nhập toàn bộ tên thủ công nếu KHÔNG muốn lấy từ kênh Voice (cách nhau dấu phẩy)",
    kenh_voice="Chọn một kênh Voice cụ thể (tùy chọn)",
)
async def random_nguoi(
    interaction: discord.Interaction,
    so_luong: app_commands.Range[int, 1, 20] = 1,
    them_nguoi: Optional[str] = None,
    bo_qua: Optional[str] = None,
    danh_sach: Optional[str] = None,
    kenh_voice: Optional[discord.VoiceChannel] = None,
) -> None:
    players, source_label, saved_extras = parse_players(interaction, danh_sach, kenh_voice, them_nguoi, bo_qua)
    if not players:
        await interaction.response.send_message(
            "❌ Không tìm thấy người chơi nào! Hãy vào một **kênh Voice** hoặc dùng `/them_nguoi` / `danh_sach`.",
            ephemeral=True,
        )
        return

    chosen = random.sample(players, min(so_luong, len(players)))
    embed = build_player_pick_embed(chosen, len(players), source_label, saved_extras)
    view = PlayerPickView(players, so_luong, source_label, get_scope_id(interaction))
    await interaction.response.send_message(embed=embed, view=view)


@bot.tree.command(name="them_nguoi", description="Lưu tạm người KHÔNG có trong Discord để tự động gộp khi chia đội/random")
@app_commands.describe(
    ten="Tên người muốn lưu tạm (cách nhau bằng dấu phẩy, VD: Tuấn, Huy). Bỏ trống để xem danh sách đang lưu."
)
async def them_nguoi_cmd(interaction: discord.Interaction, ten: Optional[str] = None) -> None:
    scope_id = get_scope_id(interaction)
    names = split_names(ten)

    if not names:
        current = get_temp_players(scope_id)
        if not current:
            await interaction.response.send_message(
                "📌 Hiện chưa có người ngoài Discord nào được lưu tạm.\n"
                "Dùng `/them_nguoi ten: Tuấn, Huy` để thêm!",
                ephemeral=True,
            )
            return
        await interaction.response.send_message(
            f"📌 **Danh sách người ngoài đang lưu tạm ({len(current)}):**\n"
            + ", ".join(f"**{p}**" for p in current),
            ephemeral=True,
        )
        return

    added = add_temp_players(scope_id, names)
    current = get_temp_players(scope_id)
    if added:
        msg = f"✅ Đã lưu tạm: **{', '.join(added)}**."
    else:
        msg = "ℹ️ Những tên này đã có sẵn trong danh sách lưu tạm rồi."

    msg += f"\n📌 **Tổng danh sách tạm hiện tại ({len(current)}):** " + ", ".join(f"**{p}**" for p in current)
    await interaction.response.send_message(msg)


@bot.tree.command(name="xoa_nguoi", description="Xóa người khỏi danh sách lưu tạm (bỏ trống để xóa hết)")
@app_commands.describe(
    ten="Tên người muốn xóa (cách nhau bằng dấu phẩy). Bỏ trống để XÓA SẠCH toàn bộ danh sách tạm."
)
async def xoa_nguoi_cmd(interaction: discord.Interaction, ten: Optional[str] = None) -> None:
    scope_id = get_scope_id(interaction)
    names = split_names(ten)
    removed, remaining = remove_temp_players(scope_id, names if names else None)

    if not removed:
        await interaction.response.send_message(
            "ℹ️ Không tìm thấy tên nào để xóa trong danh sách lưu tạm.",
            ephemeral=True,
        )
        return

    if not remaining:
        await interaction.response.send_message(
            f"🗑️ Đã xóa **{', '.join(removed)}**. Danh sách người ngoài tạm thời hiện đã trống!"
        )
    else:
        await interaction.response.send_message(
            f"🗑️ Đã xóa: **{', '.join(removed)}**.\n"
            f"📌 **Còn lại ({len(remaining)}):** " + ", ".join(f"**{p}**" for p in remaining)
        )


# --- LỆNH PHÁT NHẠC ---


@bot.tree.command(name="nhac", description="Mở nhạc từ tên bài hát hoặc link YouTube/SoundCloud vào kênh thoại")
@app_commands.describe(bai_hat="Nhập tên bài hát muốn tìm hoặc dán link YouTube/SoundCloud")
async def play_cmd(interaction: discord.Interaction, bai_hat: str) -> None:
    if not interaction.guild or not isinstance(interaction.user, discord.Member):
        await interaction.response.send_message("❌ Lệnh này chỉ dùng trong máy chủ Discord.", ephemeral=True)
        return

    if not interaction.user.voice or not isinstance(interaction.user.voice.channel, discord.VoiceChannel):
        await interaction.response.send_message("❌ Bạn cần vào một **kênh thoại (Voice)** trước khi bật nhạc!", ephemeral=True)
        return

    target_vc = interaction.user.voice.channel
    perms = target_vc.permissions_for(interaction.guild.me)
    if not perms.connect or not perms.speak:
        await interaction.response.send_message(
            "❌ Bot chưa có quyền **Kết nối (Connect)** hoặc **Nói (Speak)** trong kênh thoại này!",
            ephemeral=True,
        )
        return

    await interaction.response.defer()

    vc = interaction.guild.voice_client
    try:
        if vc is None:
            vc = await target_vc.connect(self_deaf=True)
        elif vc.channel != target_vc:
            await vc.move_to(target_vc)
    except Exception as exc:
        await interaction.followup.send(f"❌ Không thể vào kênh thoại: `{exc}`")
        return

    try:
        track = await asyncio.to_thread(extract_track_sync, bai_hat.strip(), interaction.user.display_name)
    except Exception as exc:
        await interaction.followup.send(f"❌ Không tìm/tải được bài hát: `{exc}`")
        return

    player = get_music_player(interaction.guild, bot.loop)
    player.text_channel = interaction.channel

    already_busy = vc.is_playing() or vc.is_paused()
    player.queue.append(track)

    if already_busy:
        await interaction.followup.send(
            f"➕ Đã thêm vào hàng đợi (#{len(player.queue)}): **[{track.title}]({track.webpage_url})** "
            f"`[{format_duration(track.duration)}]`"
        )
    else:
        await interaction.followup.send(f"🔎 Đã tìm thấy: **{track.title}** — đang phát...")
        await player.play_next()


@bot.tree.command(name="qua_bai", description="Chuyển sang bài hát tiếp theo trong hàng đợi")
async def skip_cmd(interaction: discord.Interaction) -> None:
    vc = interaction.guild.voice_client if interaction.guild else None
    if not vc or not (vc.is_playing() or vc.is_paused()):
        await interaction.response.send_message("❌ Hiện không có bài nào đang phát.", ephemeral=True)
        return
    vc.stop()
    await interaction.response.send_message("⏭️ Đã qua bài tiếp theo!")


@bot.tree.command(name="tam_dung", description="Tạm dừng hoặc phát tiếp bài nhạc hiện tại")
async def pause_cmd(interaction: discord.Interaction) -> None:
    vc = interaction.guild.voice_client if interaction.guild else None
    if not vc:
        await interaction.response.send_message("❌ Bot hiện không ở trong kênh thoại.", ephemeral=True)
        return
    if vc.is_playing():
        vc.pause()
        await interaction.response.send_message("⏸️ Đã tạm dừng nhạc.")
    elif vc.is_paused():
        vc.resume()
        await interaction.response.send_message("▶️ Đã phát tiếp nhạc.")
    else:
        await interaction.response.send_message("ℹ️ Hiện không có bài nào đang phát.", ephemeral=True)


@bot.tree.command(name="hang_doi", description="Xem danh sách các bài hát đang phát và đang chờ")
async def queue_cmd(interaction: discord.Interaction) -> None:
    if not interaction.guild:
        return
    player = MUSIC_PLAYERS.get(interaction.guild.id)
    if not player or (not player.current and not player.queue):
        await interaction.response.send_message("📜 Hàng đợi nhạc hiện đang trống.", ephemeral=True)
        return

    lines: list[str] = []
    if player.current:
        lines.append(
            f"**Đang phát:** [{player.current.title}]({player.current.webpage_url}) "
            f"`[{format_duration(player.current.duration)}]`"
        )
    if player.queue:
        lines.append("\n**Tiếp theo:**")
        for i, t in enumerate(list(player.queue)[:15], 1):
            lines.append(f"`{i}.` [{t.title}]({t.webpage_url}) `[{format_duration(t.duration)}]`")
        if len(player.queue) > 15:
            lines.append(f"*...và còn {len(player.queue) - 15} bài nữa*")

    embed = discord.Embed(
        title="📜 Danh sách phát nhạc",
        description="\n".join(lines),
        color=discord.Color.from_rgb(29, 185, 84),
    )
    await interaction.response.send_message(embed=embed)


@bot.tree.command(name="am_luong", description="Chỉnh âm lượng nhạc của bot (10% đến 150%, mặc định 70%)")
@app_commands.describe(muc="Mức âm lượng phần trăm (10 đến 150)")
async def volume_cmd(interaction: discord.Interaction, muc: app_commands.Range[int, 10, 150]) -> None:
    if not interaction.guild:
        return
    player = get_music_player(interaction.guild, bot.loop)
    player.set_volume(muc / 100.0)
    await interaction.response.send_message(f"🔊 Đã chỉnh âm lượng nhạc thành **{muc}%**.")


@bot.tree.command(name="tat_nhac", description="Dừng phát nhạc, xóa hàng đợi và cho bot rời kênh thoại")
async def stop_cmd(interaction: discord.Interaction) -> None:
    if not interaction.guild:
        return
    player = MUSIC_PLAYERS.get(interaction.guild.id)
    if player:
        await player.stop_and_disconnect()
    elif interaction.guild.voice_client:
        await interaction.guild.voice_client.disconnect(force=True)
    else:
        await interaction.response.send_message("ℹ️ Bot hiện không phát nhạc.", ephemeral=True)
        return
    await interaction.response.send_message("⏹️ Đã dừng nhạc, xóa hàng đợi và rời kênh thoại.")


# --- LỆNH MINI-GAME OẲN TÙ TÌ ---


@bot.tree.command(name="oantuti", description="Chơi Oẳn Tù Tì 1v1 bí mật với bạn bè hoặc với Bot")
@app_commands.describe(
    doi_thu="Tag người bạn muốn thách đấu (bỏ trống nếu muốn đấu với Bot)",
    keo="Nội dung kèo cược vui (tùy chọn, VD: Ai thua mua nước)",
)
async def oantuti_cmd(
    interaction: discord.Interaction,
    doi_thu: Optional[discord.Member] = None,
    keo: Optional[str] = None,
) -> None:
    if doi_thu is not None:
        if doi_thu.id == interaction.user.id:
            await interaction.response.send_message("❌ Không thể tự thách đấu chính mình!", ephemeral=True)
            return
        if doi_thu.bot:
            doi_thu = None

    view = RPSGameView(interaction.user, doi_thu, keo)
    embed = view.build_waiting_embed()
    ping_text = f"🔥 {doi_thu.mention}, **{interaction.user.display_name}** thách đấu Oẳn Tù Tì với bạn!" if doi_thu else None
    await interaction.response.send_message(content=ping_text, embed=embed, view=view)


def main() -> None:
    token = os.getenv("DISCORD_TOKEN", "").strip()
    if not token or token == "DAN_TOKEN_BOT_CUA_BAN_VAO_DAY":
        print("============================================================")
        print("LOI: Ban chua dan DISCORD_TOKEN vao file .env!")
        print("Hay mo file E:\\lol-random-bot\\.env va dan Token cua bot vao.")
        print("Xem chi tiet trong file HUONG_DAN.md.")
        print("============================================================")
        input("Nhan Enter de thoat...")
        return

    bot.run(token)


if __name__ == "__main__":
    main()
