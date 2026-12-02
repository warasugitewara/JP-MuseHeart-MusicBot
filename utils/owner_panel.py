# -*- coding: utf-8 -*-
from __future__ import annotations

from typing import TYPE_CHECKING

import disnake
from disnake.ext import commands

from utils.music.errors import parse_error
from utils.others import redact_secrets

if TYPE_CHECKING:
    from utils.client import BotCore


def panel_command(*args, **kwargs)-> PanelCommand:
    return commands.command(*args, **kwargs, cls=PanelCommand)


class PanelCommand(commands.Command):
    def __init__(self, func, **kwargs):
        self.emoji = kwargs.pop("emoji")
        super().__init__(func, **kwargs)
        self.hidden = kwargs.pop('hidden', True)
        self.alt_name = kwargs.pop("alt_name", self.name)


class PanelView(disnake.ui.View):

    def __init__(self, bot: BotCore):
        super().__init__(timeout=None)
        self.bot = bot

        opts = []

        for cmd in self.bot.commands:

            if not isinstance(cmd, PanelCommand):
                continue

            opts.append(disnake.SelectOption(label=cmd.alt_name, description=cmd.description, value=cmd.name,
                                             emoji=cmd.emoji))

        select = disnake.ui.Select(
            placeholder="タスクを選択してください:",
            options=opts,
            custom_id="onwer_panel_dropdown"
        )

        select.callback = self.opts_callback

        self.add_item(select)

    async def opts_callback(self, interaction: disnake.MessageInteraction):

        # Command.__call__ は各コマンドの checks (is_owner など) を通らないため、
        # interaction_check だけに依存しないようここでも確認する (多層防御)。
        if not await self.bot.is_owner(interaction.user):
            return

        txt = await self.bot.get_command(interaction.data.values[0])(interaction)

        if interaction.response.is_done():
            edit = (await interaction.original_message()).edit
        else:
            edit = interaction.response.edit_message
        interaction.message.embeds[0].description = txt or "コマンドが正常に実行されました！"
        await edit(embed=interaction.message.embeds[0], view=self)

    async def interaction_check(self, interaction: disnake.MessageInteraction):

        if not (await self.bot.is_owner(interaction.user)):
            await interaction.send("これらのオプションは私の開発者のみが使用できます。", ephemeral=True)
            return False

        return True


    async def on_error(self, error: Exception, item: disnake.ui.Item, interaction: disnake.MessageInteraction):
        interaction.message.embeds[0].description = parse_error(interaction, error)[0] or "**エラーが発生しました:**\n" \
                                     f"```py\n{redact_secrets(repr(error), self.bot)[:2020]}```"

        if not interaction.response.is_done():
            edit = interaction.response.edit_message
        else:
            edit  = (await interaction.original_message()).edit
        await edit(embed=interaction.message.embeds[0], view=self)
