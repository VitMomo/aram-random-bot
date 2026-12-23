import os
import random
from typing import Optional

import discord
from discord import app_commands
from dotenv import load_dotenv

load_dotenv()


def parse_players(
    interaction: discord.Interaction,
    danh_sach: Optional[str],
    kenh_voice: Optional[discord.VoiceChannel],
    bo_qua: Optional[str] = None,
) -> tuple[list[str], str]:
    """Lấy danh sách người chơi từ chuỗi nhập tay hoặc từ kênh Voice."""
    if danh_sach and danh_sach.strip():
        raw = danh_sach.replace("\n", ",").replace(";", ",")
        players = [p.strip() for p in raw.split(",") if p.strip()]
        source = "Danh sách nhập tay"
    else:
        target_vc = kenh_voice
        if target_vc is None and isinstance(interaction.user, discord.Member):
            if interaction.user.voice and isinstance(interaction.user.voice.channel, discord.VoiceChannel):
                target_vc = interaction.user.voice.channel

        if target_vc is None:
            return [], ""

        players = [m.display_name for m in target_vc.members if not m.bot]
        source = f"Kênh Voice: {target_vc.name}"

    if bo_qua and bo_qua.strip():
        excluded = {x.strip().lower() for x in bo_qua.replace(";", ",").split(",") if x.strip()}
        players = [p for p in players if p.lower() not in excluded]

    return players, source


def build_teams_embed(
    team_blue: list[str],
    team_red: list[str],
    source_label: str,
) -> discord.Embed:
    embed = discord.Embed(
        title="⚔️ Chia Đội Ngẫu Nhiên",
        description=f"Nguồn: **{source_label}** • Tổng: **{len(team_blue) + len(team_red)}** người chơi",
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
    embed.set_footer(text="Bấm nút bên dưới để chia lại đội nếu muốn")
    return embed


def build_player_pick_embed(chosen: list[str], total: int, source_label: str) -> discord.Embed:
    if len(chosen) == 1:
        desc = f"🏆 Người được chọn là: **{chosen[0]}**"
    else:
        desc = "\n".join(f"`{i}.` **{p}**" for i, p in enumerate(chosen, 1))
    embed = discord.Embed(
        title="🎯 Random Người Chơi",
        description=desc,
        color=discord.Color.purple(),
    )
    embed.set_footer(text=f"{source_label} • Tổng {total} người tham gia")
    return embed


class TeamResultView(discord.ui.View):
    def __init__(self, players: list[str], source_label: str) -> None:
        super().__init__(timeout=600)
        self.players = players
        self.source_label = source_label

    @discord.ui.button(label="Chia lại đội", style=discord.ButtonStyle.primary, emoji="🔄")
    async def reshuffle_teams(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        shuffled = self.players[:]
        random.shuffle(shuffled)
        mid = (len(shuffled) + 1) // 2
        embed = build_teams_embed(shuffled[:mid], shuffled[mid:], self.source_label)
        await interaction.response.edit_message(embed=embed, view=self)


class PlayerPickView(discord.ui.View):
    def __init__(self, players: list[str], count: int, source_label: str) -> None:
        super().__init__(timeout=600)
        self.players = players
        self.count = count
        self.source_label = source_label

    @discord.ui.button(label="Bốc thăm lại", style=discord.ButtonStyle.primary, emoji="🎲")
    async def repick(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        chosen = random.sample(self.players, min(self.count, len(self.players)))
        embed = build_player_pick_embed(chosen, len(self.players), self.source_label)
        await interaction.response.edit_message(embed=embed, view=self)


class PlayerRandomBot(discord.Client):
    def __init__(self) -> None:
        intents = discord.Intents.default()
        super().__init__(intents=intents)
        self.tree = app_commands.CommandTree(self)

    async def setup_hook(self) -> None:
        synced = await self.tree.sync()
        print(f"[Discord] Đã đồng bộ {len(synced)} lệnh slash.")

    async def on_ready(self) -> None:
        print(f"[Bot Online] Đã đăng nhập với tên: {self.user} (ID: {self.user.id})")
        await self.change_presence(
            activity=discord.Game(name="ARAM • /chia_doi & /random_nguoi")
        )


bot = PlayerRandomBot()


@bot.tree.command(name="chia_doi", description="Chia 2 đội Xanh/Đỏ ngẫu nhiên từ kênh Voice hoặc danh sách nhập tay")
@app_commands.describe(
    danh_sach="Nhập tên người chơi cách nhau bằng dấu phẩy (bỏ trống để tự lấy người trong kênh Voice)",
    bo_qua="Tên người muốn loại ra (VD người chỉ ngồi nghe, cách nhau bằng dấu phẩy)",
    kenh_voice="Chọn một kênh Voice cụ thể (tùy chọn)",
)
async def chia_doi(
    interaction: discord.Interaction,
    danh_sach: Optional[str] = None,
    bo_qua: Optional[str] = None,
    kenh_voice: Optional[discord.VoiceChannel] = None,
) -> None:
    players, source_label = parse_players(interaction, danh_sach, kenh_voice, bo_qua)
    if len(players) < 2:
        await interaction.response.send_message(
            "❌ Cần ít nhất **2 người chơi**!\n"
            "• Hãy vào một **kênh Voice** rồi gõ `/chia_doi`, HOẶC\n"
            "• Nhập thủ công: `/chia_doi danh_sach: Minh, Hùng, Nam, Linh`",
            ephemeral=True,
        )
        return

    shuffled = players[:]
    random.shuffle(shuffled)
    mid = (len(shuffled) + 1) // 2
    embed = build_teams_embed(shuffled[:mid], shuffled[mid:], source_label)
    view = TeamResultView(players, source_label)
    await interaction.response.send_message(embed=embed, view=view)


@bot.tree.command(name="random_nguoi", description="Bốc thăm ngẫu nhiên 1 hoặc nhiều người chơi (từ kênh Voice hoặc nhập tên)")
@app_commands.describe(
    so_luong="Số người muốn bốc thăm (mặc định: 1)",
    danh_sach="Nhập tên cách nhau bằng dấu phẩy (bỏ trống để lấy người trong kênh Voice)",
    bo_qua="Tên người muốn loại ra (cách nhau bằng dấu phẩy)",
    kenh_voice="Chọn một kênh Voice cụ thể (tùy chọn)",
)
async def random_nguoi(
    interaction: discord.Interaction,
    so_luong: app_commands.Range[int, 1, 20] = 1,
    danh_sach: Optional[str] = None,
    bo_qua: Optional[str] = None,
    kenh_voice: Optional[discord.VoiceChannel] = None,
) -> None:
    players, source_label = parse_players(interaction, danh_sach, kenh_voice, bo_qua)
    if not players:
        await interaction.response.send_message(
            "❌ Không tìm thấy người chơi nào! Hãy vào một **kênh Voice** hoặc truyền `danh_sach` (VD: `An, Bình, Chi`).",
            ephemeral=True,
        )
        return

    chosen = random.sample(players, min(so_luong, len(players)))
    embed = build_player_pick_embed(chosen, len(players), source_label)
    view = PlayerPickView(players, so_luong, source_label)
    await interaction.response.send_message(embed=embed, view=view)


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
