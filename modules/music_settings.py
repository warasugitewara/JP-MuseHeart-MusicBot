# -*- coding: utf-8 -*-
from __future__ import annotations

import asyncio
import datetime
import os
import pickle
import random
import string
import traceback
from base64 import b64decode
from typing import TYPE_CHECKING, Union, Optional

import disnake
import humanize
from disnake.ext import commands

from utils.db import DBModel
from utils.music.converters import perms_translations, time_format
from utils.music.errors import GenericError, NoVoice
from utils.music.interactions import SkinEditorMenu, EmbedPaginatorInteraction, ButtonInteraction
from utils.music.models import LavalinkPlayer
from utils.others import send_idle_embed, CustomContext, select_bot_pool, pool_command, CommandArgparse, update_inter

if TYPE_CHECKING:
    from utils.client import BotCore

channel_perms = ("send_messages", "embed_links", "read_messages")

thread_perms = ("send_messages_in_threads", "embed_links", "read_messages")

forum_perms = ("create_forum_threads", "send_messages_in_threads", "read_messages", "embed_links")

def check_channel_perm(channel: Union[disnake.StageChannel, disnake.VoiceChannel, disnake.ForumChannel, disnake.TextChannel]):

    if isinstance(channel, disnake.ForumChannel):
        missing_perms = [p for p, v in channel.permissions_for(channel.guild.me) if p in forum_perms and not v]
    elif isinstance(channel, disnake.Thread):
        missing_perms = [p for p,v in channel.parent.permissions_for(channel.guild.me) if p in thread_perms and not v]
    else:
        missing_perms = [p for p, v in channel.permissions_for(channel.guild.me) if p in channel_perms and not v]

    if missing_perms:
        raise GenericError(
            f"**{channel.guild.me.mention} はチャンネル {channel.mention}で以下の必要な権限を持っていません** ```ansi\n" +
            "\n".join(f"[0;33m{perms_translations.get(p, p)}[0m" for p in missing_perms) + "```")


class SkinSelector(disnake.ui.View):

    def __init__(
            self,
            ctx: Union[disnake.ApplicationCommandInteraction, CustomContext],
            embed: disnake.Embed,
            select_opts: list,
            static_select_opts: list,
            global_select_opts: list = None,
            global_static_select_opts: list = None,
            global_mode=False,
    ):
        super().__init__(timeout=180)
        self.ctx = ctx
        self.interaction: Optional[disnake.MessageInteraction] = None
        self.global_mode = global_mode
        self.skin_selected = None
        self.static_skin_selected = None
        self.select_opts = select_opts
        self.static_select_opts = static_select_opts
        self.global_select_opts = global_select_opts
        self.global_static_select_opts = global_static_select_opts
        self.embed = embed

        if not global_mode:
            self.skin_selected = [s.value for s in select_opts if s.default][0]
            self.static_skin_selected = [s.value for s in static_select_opts if s.default][0]
        else:
            try:
                self.skin_selected = [s.value for s in global_select_opts if s.default][0]
            except IndexError:
                self.skin_selected = self.ctx.bot.pool.default_skin
            try:
                self.static_skin_selected = [s.value for s in global_static_select_opts if s.default][0]
            except IndexError:
                self.static_skin_selected = self.ctx.bot.pool.default_static_skin

        self.rebuild_selects()

    def rebuild_selects(self):

        self.clear_items()

        if not self.global_mode:
            self.embed.title = "スキン選択 (選択したボットに適用)"

            for s in self.select_opts:
                s.default = self.skin_selected == s.value

            for s in self.static_select_opts:
                s.default = self.static_skin_selected == s.value

            select_opts = self.select_opts
            static_select_opts = self.static_select_opts

        else:
            self.embed.title = "スキン選択 (サーバーの全ボットに適用)"

            for s in self.global_select_opts:
                s.default = self.skin_selected == s.value

            for s in self.global_static_select_opts:
                s.default = self.static_skin_selected == s.value

            select_opts = self.global_select_opts
            static_select_opts = self.global_static_select_opts

        select_opts = disnake.ui.Select(options=select_opts, min_values=1, max_values=1)
        select_opts.callback = self.skin_callback
        self.add_item(select_opts)

        static_select_opts = disnake.ui.Select(options=static_select_opts, min_values=1, max_values=1)
        static_select_opts.callback = self.static_skin_callback
        self.add_item(static_select_opts)

        global_mode = disnake.ui.Button(label=("無効化" if self.global_mode else "有効化") + " グローバルモード ", emoji="🌐")
        global_mode.callback = self.mode_callback
        self.add_item(global_mode)

        confirm_button = disnake.ui.Button(label="保存", emoji="💾")
        confirm_button.callback = self.confirm_callback
        self.add_item(confirm_button)

        cancel_button = disnake.ui.Button(label="キャンセル", emoji="❌")
        cancel_button.callback = self.stop_callback
        self.add_item(cancel_button)

    async def interaction_check(self, inter: disnake.MessageInteraction) -> bool:

        if inter.author.id == self.ctx.author.id:
            return True

        await inter.send(f"{self.ctx.author.mention} のみがここで操作できます！", ephemeral=True)
        return False

    async def skin_callback(self, inter: disnake.MessageInteraction):
        self.skin_selected = inter.data.values[0]
        self.rebuild_selects()
        await inter.response.edit_message(view=self)

    async def static_skin_callback(self, inter: disnake.MessageInteraction):
        self.static_skin_selected = inter.data.values[0]
        self.rebuild_selects()
        await inter.response.edit_message(view=self)

    async def mode_callback(self, inter: disnake.MessageInteraction):
        self.global_mode = not self.global_mode
        self.rebuild_selects()
        await inter.response.edit_message(view=self, embed=self.embed)

    async def confirm_callback(self, inter: disnake.MessageInteraction):
        self.interaction = inter
        self.stop()

    async def stop_callback(self, inter: disnake.MessageInteraction):
        self.interaction = inter
        self.skin_selected = None
        self.stop()


class PlayerSettings(disnake.ui.View):

    def __init__(self, ctx: Union[disnake.ApplicationCommandInteraction, CustomContext], bot: BotCore, data: dict):
        super().__init__()
        self.ctx = ctx
        self.bot = bot
        self.enable_autoplay = data["autoplay"]
        self.check_other_bots_in_vc = data['check_other_bots_in_vc']
        self.enable_restrict_mode = data['enable_restrict_mode']
        self.default_player_volume = data['default_player_volume']
        self.message: Optional[disnake.Message] = None
        self.load_buttons()

    def load_buttons(self):

        self.clear_items()

        player_volume_select = disnake.ui.Select(
            placeholder="デフォルトの音量を選択してください。",
            options=[
                        disnake.SelectOption(label=f"デフォルト音量: {i}", default=i == self.default_player_volume,
                                             value=str(i)) for i in range(5, 101, 5)
                    ] + [
                disnake.SelectOption(label=f"デフォルト音量: {i}", default=i == self.default_player_volume,
                                     description="注意: 100%を超えると音質が悪くなる可能性があります。",
                                     value=str(i)) for i in range(110, 151, 10)
            ]
        )

        player_volume_select.callback = self.volume_callback
        self.add_item(player_volume_select)

        check_other_bots_button = disnake.ui.Button(label="互換性のないボットと接続しない。",
                                                    emoji="✅" if self.check_other_bots_in_vc else "🚫")
        check_other_bots_button.callback = self.check_other_bots_callback
        self.add_item(check_other_bots_button)

        restrict_mode_button = disnake.ui.Button(label="制限モード",
                                                    emoji="✅" if self.enable_restrict_mode else "🚫")
        restrict_mode_button.callback = self.restrict_mode_callback
        self.add_item(restrict_mode_button)

        check_autoplay_button = disnake.ui.Button(label="自動再生",
                                                    emoji="✅" if self.enable_autoplay else "🚫")
        check_autoplay_button.callback = self.autoplay_callback
        self.add_item(check_autoplay_button)

        close_button = disnake.ui.Button(label="保存/閉じる", emoji="💾")
        close_button.callback = self.close_callback
        self.add_item(close_button)

    async def check_other_bots_callback(self, interaction: disnake.MessageInteraction):
        self.check_other_bots_in_vc = not self.check_other_bots_in_vc
        self.load_buttons()
        await interaction.response.edit_message(view=self)

    async def restrict_mode_callback(self, interaction: disnake.MessageInteraction):
        self.enable_restrict_mode = not self.enable_restrict_mode
        self.load_buttons()
        await interaction.response.edit_message(view=self)

    async def volume_callback(self, interaction: disnake.MessageInteraction):
        self.default_player_volume = int(interaction.data.values[0])
        self.load_buttons()
        await interaction.response.edit_message(view=self)

    async def autoplay_callback(self, interaction: disnake.MessageInteraction):
        self.enable_autoplay = not self.enable_autoplay
        self.load_buttons()
        await interaction.response.edit_message(view=self)

    async def close_callback(self, interaction: disnake.MessageInteraction):

        try:
            if isinstance(self.ctx, CustomContext):
                await self.message.edit(content="変更が正常に保存されました！", view=None, embed=None)
            else:
                await self.ctx.edit_original_message(content="変更が正常に保存されました！", view=None, embed=None)
        except Exception:
            traceback.print_exc()
        await self.save_data()
        self.stop()

    async def interaction_check(self, inter: disnake.MessageInteraction) -> bool:

        if inter.author.id == self.ctx.author.id:
            return True

        await inter.send(f"{self.ctx.author.mention} のみがここで操作できます！", ephemeral=True)
        return False

    async def save_data(self):
        guild_data = await self.bot.get_data(self.ctx.guild_id, db_name=DBModel.guilds)
        guild_data['autoplay'] = self.enable_autoplay
        guild_data['check_other_bots_in_vc'] = self.check_other_bots_in_vc
        guild_data['enable_restrict_mode'] = self.enable_restrict_mode
        guild_data['default_player_volume'] = int(self.default_player_volume)

        await self.bot.update_data(self.ctx.guild_id, guild_data, db_name=DBModel.guilds)

        try:
            player: LavalinkPlayer = self.bot.music.players[self.ctx.guild_id]
        except KeyError:
            pass
        else:
            await player.process_save_queue()

    async def on_timeout(self):

        if isinstance(self.ctx, CustomContext):
            await self.message.edit(
                embed=disnake.Embed(description="**タイムアウト...**", color=self.bot.get_color()), view=None
            )
        else:
            await self.ctx.edit_original_message(
                embed=disnake.Embed(description="**タイムアウト...**", color=self.bot.get_color()), view=None
            )

        await self.save_data()

        self.stop()


class MusicSettings(commands.Cog):

    emoji = "🔧"
    name = "設定"
    desc_prefix = f"[{emoji} {name}] | "

    def __init__(self, bot: BotCore):
        self.bot = bot
        self.invite_cooldown = commands.CooldownMapping.from_cooldown(rate=1, per=45, type=commands.BucketType.guild)

    player_settings_cd = commands.CooldownMapping.from_cooldown(1, 5, commands.BucketType.guild)
    player_settings_mc = commands.MaxConcurrency(1, per=commands.BucketType.guild, wait=False)

    @commands.has_guild_permissions(manage_guild=True)
    @commands.command(
        name="playersettings", aliases=["ps", "settings"],
        description="プレイヤーのデフォルト設定を変更します。",
        cooldown=player_settings_cd, max_concurrency=player_settings_mc
    )
    async def player_settings_legacy(self, ctx: CustomContext):
        await self.player_settings.callback(self=self, interaction=ctx)

    @commands.slash_command(
        description=f"{desc_prefix}プレイヤーのデフォルト設定を変更します。",
        default_member_permissions=disnake.Permissions(manage_guild=True)
    )
    @commands.contexts(guild=True)
    async def player_settings(self, interaction: disnake.ApplicationCommandInteraction):

        inter, bot = await select_bot_pool(interaction, return_new=True)

        if not bot:
            return

        await inter.response.defer(ephemeral=True)

        guild_data = await bot.get_data(inter.guild_id, db_name=DBModel.guilds)

        try:
            func = inter.store_message.edit
        except AttributeError:
            try:
                func = inter.edit_original_message
            except AttributeError:
                func = inter.send

        view = PlayerSettings(inter, bot, guild_data)

        view.message = await func(
            embed=disnake.Embed(
                description="**プレイヤーのデフォルト設定を調整:**",
                color=self.bot.get_color()
            ).set_author(name=str(bot.user), icon_url=bot.user.display_avatar.url), view=view
        )

        await view.wait()

    setup_cd = commands.CooldownMapping.from_cooldown(1, 20, commands.BucketType.guild)
    setup_mc =commands.MaxConcurrency(1, per=commands.BucketType.guild, wait=False)

    setup_args = CommandArgparse()
    setup_args.add_argument('-reset', '--reset', '-purge', '--purge', action="store_true",
                             help="選択したチャンネルのメッセージを削除（最大100件、フォーラムでは無効）。")

    @commands.has_guild_permissions(manage_guild=True)
    @commands.command(
        name="setup", aliases=["songrequestchannel", "sgrc"], usage="{prefix}{cmd} [id|#チャンネル]\n例: {prefix}{cmd} #チャンネル",
        description="音楽リクエスト専用チャンネルを作成/選択し、プレイヤーを固定します。",
        cooldown=setup_cd, max_concurrency=setup_mc, extras={"flags": setup_args}
    )
    async def setup_legacy(
            self,
            ctx: CustomContext,
            channel: Union[disnake.TextChannel, disnake.VoiceChannel, disnake.ForumChannel, None] = None, *args
    ):

        args, unknown = ctx.command.extras['flags'].parse_known_args(args)

        await self.setup.callback(self=self, interaction=ctx, target=channel,
                                  purge_messages=args.reset)

    @commands.slash_command(
        description=f"{desc_prefix}音楽リクエスト専用チャンネルを作成/選択し、プレイヤーを固定します。",
        default_member_permissions=disnake.Permissions(manage_guild=True), cooldown=setup_cd, max_concurrency=setup_mc
    )
    @commands.contexts(guild=True)
    async def setup(
            self,
            interaction: disnake.ApplicationCommandInteraction,
            target: Union[disnake.TextChannel, disnake.VoiceChannel, disnake.ForumChannel, disnake.StageChannel] = commands.Param(
                name="channel", default=None, description="既存のチャンネルを選択"
            ),
            purge_messages: str = commands.Param(
                name="clear_messages", default="no",
                description="選択したチャンネルのメッセージを削除（最大100件、フォーラムでは無効）。",
                choices=[
                    disnake.OptionChoice(
                        disnake.Localized("Yes", data={disnake.Locale.ja: "はい"}), "yes"
                    ),
                    disnake.OptionChoice(
                        disnake.Localized("No", data={disnake.Locale.ja: "いいえ"}), "no"
                    )
                ],
            )
    ):

        inter, bot = await select_bot_pool(interaction, return_new=True)

        if not bot:
            return

        guild = bot.get_guild(inter.guild_id)

        channel = bot.get_channel(inter.channel.id)

        if target and bot != self.bot:
            target = bot.get_channel(target.id)

        channel_name = f'{bot.user.name} Song Request'

        if isinstance(target, disnake.ForumChannel) and not isinstance(inter, CustomContext):

            await inter.response.send_modal(
                title="投稿の名前を選択してください（30秒以内）",
                custom_id=str(inter.id),
                components=[
                    disnake.ui.TextInput(
                        style=disnake.TextInputStyle.short,
                        label="名前",
                        custom_id="forum_title",
                        min_length=4,
                        max_length=30,
                        value=channel_name[:30],
                        required=True
                    )
                ]
            )

            try:
                modal_inter: disnake.ModalInteraction = await inter.bot.wait_for("modal_submit", timeout=30,
                                                                           check=lambda i: i.data.custom_id == str(inter.id))
            except asyncio.TimeoutError:
                if isinstance(inter, disnake.MessageInteraction):
                    try:
                        await inter.delete_original_message()
                    except:
                        pass
                return

            if isinstance(inter, disnake.MessageInteraction):
                try:
                    await inter.delete_original_message()
                except:
                    pass

            update_inter(interaction, modal_inter)
            inter = modal_inter
            channel_name = inter.text_values["forum_title"]

        perms_dict = {
            "embed_links": True,
            "send_messages": True,
            "send_messages_in_threads": True,
            "read_messages": True,
            "create_public_threads": True,
            "read_message_history": True,
            "manage_messages": True,
            "manage_channels": True,
            "attach_files": True,
        }

        if guild.me.guild_permissions.administrator:
            perms_dict["manage_permissions"] = True

        channel_kwargs = {
            "overwrites": {
                guild.me: disnake.PermissionOverwrite(**perms_dict)
            }
        }

        await inter.response.defer(ephemeral=True)

        guild_data = await bot.get_data(inter.guild_id, db_name=DBModel.guilds)

        original_message = None
        existing_channel = True

        try:
            player: LavalinkPlayer = bot.music.players[guild.id]
            if player.static:
                original_message = player.message
        except KeyError:
            player = None

        if not original_message:

            try:
                channel_db = bot.get_channel(int(guild_data["player_controller"]["channel"])) or \
                             await bot.fetch_channel(int(guild_data["player_controller"]["channel"]))
                original_message = await channel_db.fetch_message(int(guild_data["player_controller"]["message_id"]))
            except:
                pass

        embed_archived = disnake.Embed(
            description=f"**この音楽リクエストチャンネルはメンバー {inter.author.mention} によって再設定されました。**",
            color=bot.get_color(guild.me)
        )

        async def get_message(original_message, target):

            if original_message and original_message.channel != target and original_message.guild.id == target.guild.id:

                try:
                    if isinstance(original_message.channel.parent, disnake.ForumChannel):
                        await original_message.thread.delete(reason=f"プレイヤーが {inter.author} によって再設定されました。")
                        return
                except AttributeError:
                    pass
                except Exception:
                    traceback.print_exc()
                    return

                try:
                    await original_message.edit(content=None, embed=embed_archived, view=None)
                except:
                    pass

                try:
                    await original_message.thread.edit(
                        archived=True,
                        locked=True,
                        reason=f"プレイヤーが {inter.author} によって再設定されました。"
                    )
                except:
                    pass

            else:
                return original_message

        if not target:
            try:
                id_ = inter.id
            except AttributeError:
                id_ = ""

            kwargs_msg = {}
            try:
                func = inter.edit_original_message
            except Exception:
                try:
                    func = inter.store_message.edit
                except Exception:
                    try:
                        func = inter.response.edit_message
                    except Exception:
                        func = inter.send
                        kwargs_msg = {"ephemeral": True}

            buttons = [
                disnake.ui.Button(label="テキストチャンネルを作成", custom_id=f"text_channel_{id_}", emoji="💬", disabled=not guild.me.guild_permissions.manage_channels),
                disnake.ui.Button(label="ボイスチャンネルを作成", custom_id=f"voice_channel_{id_}", emoji="🔊", disabled=not guild.me.guild_permissions.manage_channels),
                disnake.ui.Button(label="キャンセル", custom_id=f"voice_channel_cancel_{id_}", emoji="❌")
            ]

            if "COMMUNITY" in guild.features:
                buttons.insert(2, disnake.ui.Button(label="ステージチャンネルを作成", custom_id=f"stage_channel_{id_}",
                                  emoji="<:stagechannel:1077351815533826209>", disabled=not guild.me.guild_permissions.manage_channels))

            color = self.bot.get_color(guild.me)

            embeds = [
                disnake.Embed(
                    description="**チャンネルを選択 " + ("または下のボタンをクリックして音楽リクエスト用の新しいチャンネルを作成してください。" if guild.me.guild_permissions.manage_channels else "以下:") +'**' ,
                    color=color
                ).set_footer(text="45秒以内にオプションを選択/クリックしてください。")
            ]

            if not guild.me.guild_permissions.manage_channels:
                embeds.append(
                    disnake.Embed(
                        description=f"チャンネル作成ボタンは無効になっています。ボット **{bot.user.mention}** "
                                    "がサーバーで**チャンネルの管理**権限を持っていないためです。",
                        color=color
                    )
                )

            disnake.Embed(color=color).set_footer(
                text="注意: フォーラムチャンネルを使用する場合は、下のチャンネルリストから選択する必要があります"
                     "（ない場合は、手動でフォーラムチャンネルを作成してからこのコマンドを再度使用してください）。"
            )

            msg_select = await func(
                embeds=embeds,
                components=[
                    disnake.ui.ChannelSelect(
                        custom_id=f"existing_channel_{id_}",
                        min_values=1, max_values=1,
                        channel_types=[
                            disnake.ChannelType.text,
                            disnake.ChannelType.voice,
                            disnake.ChannelType.stage_voice,
                            disnake.ChannelType.forum
                        ]
                    ),
                ] + buttons,
                **kwargs_msg
            )

            if isinstance(inter, CustomContext):
                bot_inter = bot
                check = (lambda i: i.message.id == msg_select.id and i.author.id == inter.author.id)
            else:
                bot_inter = inter.bot
                check = (lambda i: i.data.custom_id.endswith(f"_{id_}") and i.author.id == inter.author.id)

            done, pending = await asyncio.wait([
                bot_inter.loop.create_task(bot_inter.wait_for('button_click', check=check)),
                bot_inter.loop.create_task(bot_inter.wait_for('dropdown', check=check))
            ],
                timeout=45, return_when=asyncio.FIRST_COMPLETED)

            for future in pending:
                future.cancel()

            if not done:

                try:
                    inter.application_command.reset_cooldown(inter)
                except AttributeError:
                    try:
                        inter.command.reset_cooldown(inter)
                    except Exception:
                        pass

                if msg_select:
                    func = msg_select.edit
                else:
                    try:
                        func = (await inter.original_message()).edit
                    except:
                        func = inter.message.edit

                try:
                    await func(
                        embed=disnake.Embed(
                            description="**タイムアウト！**",
                            color=disnake.Color.red()
                        ),
                        components=None
                    )
                except disnake.NotFound:
                    pass
                except Exception:
                    traceback.print_exc()

                return

            inter_message = done.pop().result()

            update_inter(interaction, inter_message)

            if inter_message.data.custom_id.startswith("voice_channel_cancel"):

                await inter_message.response.edit_message(
                    embed=disnake.Embed(
                        description="**操作がキャンセルされました...**",
                        color=self.bot.get_color(guild.me),
                    ), components=None
                )
                return

            if channel.category and channel.category.permissions_for(guild.me).send_messages:
                target = channel.category
            else:
                target = guild

            if inter_message.data.custom_id.startswith("existing_channel_"):
                target = bot.get_channel(int(inter_message.data.values[0]))
                existing_channel = True

            else:

                if not guild.me.guild_permissions.manage_channels:
                    raise GenericError(f"**ボット {bot.user.mention} は新しいチャンネルを作成するためのチャンネル管理権限を持っていません。**")

                await inter_message.response.defer()
                if inter_message.data.custom_id.startswith("voice_channel_"):
                    target = await target.create_voice_channel(f"{bot.user.name} player controller", **channel_kwargs)
                elif inter_message.data.custom_id.startswith("stage_channel_"):
                    target = await target.create_stage_channel(f"{bot.user.name} player controller", **channel_kwargs)
                else:
                    target = await target.create_text_channel(f"{bot.user.name} player controller", **channel_kwargs)

                existing_channel = False

            inter = inter_message

        if target == guild.public_updates_channel:
            raise GenericError("**Discordのアップデートチャンネルは使用できません。**")

        if target == guild.rules_channel:
            raise GenericError("**ルールチャンネルは使用できません。**")

        check_channel_perm(target)

        if isinstance(target, disnake.ForumChannel):

            channel_kwargs.clear()

            if not target.permissions_for(guild.me).create_forum_threads:
                raise GenericError(f"**{bot.user.mention} はチャンネルに投稿する権限を持っていません {target.mention}.**")

            try:
                id_ = f"modal_{inter.id}"
            except AttributeError:
                id_ = f"modal_{inter.message.id}"

            if not inter.response.is_done():

                await inter.response.send_modal(
                    title="フォーラム投稿の名前を設定",
                    custom_id=id_,
                    components=[
                        disnake.ui.TextInput(
                            style=disnake.TextInputStyle.short,
                            label="名前",
                            custom_id="forum_title",
                            min_length=4,
                            max_length=30,
                            value=channel_name[:30],
                            required=True
                        )
                    ]
                )

                try:
                    modal_inter: disnake.ModalInteraction = await inter.bot.wait_for("modal_submit", timeout=30, check=lambda i: i.custom_id == id_)
                except asyncio.TimeoutError:
                    try:
                        func = inter.edit_original_message
                    except AttributeError:
                        func = msg_select.edit
                    await func(embed=disnake.Embed(description="### タイムアウト！", color=bot.get_color(guild.me)), view=None)
                    return

                try:
                    await msg_select.delete()
                except:
                    pass

                update_inter(interaction, modal_inter)
                inter = modal_inter

                await inter.response.defer()

                channel_name = inter.text_values["forum_title"]

            thread = None
            message = None

            for t in target.threads:
                if t.owner_id == bot.user.id:
                    try:
                        message = await t.fetch_message(t.id)
                    except disnake.NotFound:
                        continue
                    thread = t
                    thread_kw = {}
                    if thread.locked and target.permissions_for(target.guild.me).manage_threads:
                        thread_kw.update({"locked": False, "archived": False})
                    elif thread.archived:
                        thread_kw["archived"] = False
                    if thread_kw:
                        await t.edit(**thread_kw)
                    break

            if not thread and guild.me.guild_permissions.read_message_history:
                async for t in target.archived_threads(limit=100):
                    if t.owner_id == bot.user.id:
                        try:
                            message = await t.fetch_message(t.id)
                        except disnake.NotFound:
                            continue
                        thread = t
                        thread_kw = {}
                        if thread.locked and target.permissions_for(target.guild.me).manage_threads:
                            thread_kw.update({"locked": False, "archived": False})
                        elif thread.archived:
                            thread_kw["archived"] = False
                        if thread_kw:
                            await t.edit(**thread_kw)
                        break

            if not thread:

                if not target.permissions_for(guild.me).manage_threads:
                    raise GenericError(
                        f"**{bot.user.mention} はチャンネルでスレッドを管理する権限を持っていません {target.mention}.**\n"
                        f"`注意: 一時的にこの権限を付与し、コマンドを再度使用した後に権限を削除できます。`")

                """if not target.permissions_for(guild.me).create_forum_threads:
                    raise GenericError(
                        f"**{bot.user.mention} はチャンネルに投稿する権限を持っていません {target.mention}.**")"""

                thread_wmessage = await target.create_thread(
                    name=channel_name,
                    content="音楽リクエスト用の投稿です。",
                    auto_archive_duration=10080,
                    slowmode_delay=5,
                )
                message = thread_wmessage.message

            message = await send_idle_embed(target=message, bot=bot, force=True,
                                            guild_data=guild_data)

            target = message.channel

            await get_message(original_message, target)

        else:

            if existing_channel and not guild.me.guild_permissions.administrator and not target.permissions_for(guild.me).manage_permissions:
                raise GenericError(f"**{guild.me.mention} は管理者権限またはチャンネルの権限を管理する権限を持っていません "
                                   f"{target.mention}** 音楽リクエストシステムが正常に機能するために "
                                   f"必要な権限を編集することができません。\n\n"
                                   f"管理者権限を付与したくない場合、またはチャンネル"
                                   f" {target.mention} の権限を編集したくない場合は、対象チャンネルを選択せずに"
                                   f"コマンドを使用できます。")

            if not target.permissions_for(guild.me).read_messages:
                raise GenericError(f"{bot.user.mention} チャンネルでメッセージを読む権限 {target.mention}")

            if purge_messages == "yes":
                await target.purge(limit=100, check=lambda m: m.author != guild.me or not m.thread)

            message = await get_message(original_message, target)

            if not message:

                async for m in target.history(limit=100):

                    if m.author == guild.me and m.thread:
                        message = m
                        break

        if existing_channel:
            try:
                await target.edit(**channel_kwargs)
            except:
                traceback.print_exc()

        channel = target

        msg = f"{inter.author.mention}, 音楽リクエストシステムがチャンネルに設定されました <#{channel.id}> ボット: {bot.user.mention}"

        if player and player.text_channel != target:
            if player.static:
                try:
                    await player.message.thread.edit(
                        archived=True,
                        locked=True,
                        reason=f"プレイヤーが {inter.author} によって再設定されました。"
                    )
                except:
                    pass
            else:
                try:
                    await player.message.delete()
                except:
                    pass
            if not message or message.channel.id != channel.id:
                message = await send_idle_embed(channel, bot=bot, force=True, guild_data=guild_data)
            player.message = message
            player.static = True
            player.text_channel = channel
            player.setup_hints()
            player.setup_features()
            await player.invoke_np(force=True)

        elif not message or message.channel.id != channel.id:
            message = await send_idle_embed(channel, bot=bot, force=True, guild_data=guild_data)

        if isinstance(channel, disnake.TextChannel):
            if not message.thread:
                if channel.permissions_for(guild.me).create_public_threads:
                    await message.create_thread(name="Song-Requests", auto_archive_duration=10080)
            else:
                thread_kw = {}
                if message.thread.locked and message.thread.permissions_for(guild.me).manage_threads:
                    thread_kw.update({"locked": False, "archived": False})
                elif message.thread.archived and message.thread.owner_id == bot.user.id:
                    thread_kw["archived"] = False
                if thread_kw:
                    await message.thread.edit(reason=f"音楽リクエストが {inter.author} によって再有効化されました。", **thread_kw)
        elif player and isinstance(channel, (disnake.VoiceChannel, disnake.StageChannel)) and player.guild.me.voice.channel != channel:
            await player.connect(channel.id)

        guild_data['player_controller']['channel'] = str(channel.id)
        guild_data['player_controller']['message_id'] = str(message.id)
        await bot.update_data(guild.id, guild_data, db_name=DBModel.guilds)

        reset_txt = f"{inter.prefix}reset" if isinstance(inter, CustomContext) else "/reset"

        embed = disnake.Embed(
            description=f"**{msg}**\n\n注意: この設定を元に戻す場合は、コマンド {reset_txt} を使用するか、"
                        f"チャンネル/投稿を削除してください {channel.mention}",
            color=bot.get_color(guild.me)
        )

        if not inter.response.is_done():
            try:
                await inter.response.edit_message(embed=embed, components=None)
            except AttributeError:
                await inter.send(embed=embed)
        try:
            await inter.edit_original_message(embed=embed, components=None)
        except (AttributeError, disnake.InteractionNotEditable):
            try:
                await inter.response.edit_message(embed=embed, components=None)
            except:
                await inter.send(embed=embed, ephemeral=True)

    @commands.has_guild_permissions(manage_guild=True)
    @commands.bot_has_guild_permissions(manage_threads=True)
    @commands.command(
        name="reset",
        description="音楽リクエストチャンネルに関連する設定をリセットします。",
        cooldown=setup_cd, max_concurrency=setup_mc
    )
    async def reset_legacy(self, ctx: CustomContext, *, delete_channel: str = None):

        if delete_channel == "--delete":
            delete_channel = "sim"

        await self.reset.callback(self=self, interaction=ctx, delete_channel=delete_channel)

    @commands.slash_command(
        description=f"{desc_prefix}音楽リクエストチャンネルに関連する設定をリセットします。",
        default_member_permissions=disnake.Permissions(manage_guild=True), cooldown=setup_cd, max_concurrency=setup_mc
    )
    @commands.contexts(guild=True)
    async def reset(
            self,
            interaction: disnake.ApplicationCommandInteraction,
            delete_channel: str = commands.Param(
                name="delete_channel",
                description="プレイヤーコントローラーのチャンネルを削除", default=None, choices=["はい", "いいえ"]
            )
    ):

        inter, bot = await select_bot_pool(interaction)

        if not bot:
            return

        await inter.response.defer(ephemeral=True)

        guild = bot.get_guild(inter.guild_id) or inter.guild

        if not guild.me.guild_permissions.manage_threads:
            raise GenericError(f"権限がありません: **{perms_translations['manage_threads']}** サーバーで。")

        channel_inter = bot.get_channel(inter.channel.id)

        guild_data = await bot.get_data(inter.guild_id, db_name=DBModel.guilds)

        try:
            channel = bot.get_channel(int(guild_data['player_controller']['channel'])) or \
                      await bot.fetch_channel(int(guild_data['player_controller']['channel']))
        except:
            channel = None

        if not channel or channel.guild.id != inter.guild_id:
            raise GenericError(f"**ボットに音楽リクエストチャンネルが設定されていません {bot.user.mention} （またはチャンネルが削除されました）。**")

        try:
            if isinstance(channel.parent, disnake.ForumChannel):
                await channel.delete(reason=f"{inter.author.id} がプレイヤーをリセットしました")
                if channel_inter != channel:
                    await inter.edit_original_message("投稿が正常に削除されました！", embed=None, components=None)

                try:
                    player: LavalinkPlayer = bot.music.players[guild.id]
                except KeyError:
                    pass
                else:
                    player.static = False
                    player.message = None
                    player.text_channel = channel_inter
                    player.process_hint()
                    await player.invoke_np(force=True)

                return

        except AttributeError:
            pass

        try:
            original_message = await channel.fetch_message(int(guild_data["player_controller"]["message_id"]))
        except:
            original_message = None

        guild_data["player_controller"].update({
            "message_id": None,
            "channel": None
        })

        await bot.update_data(guild.id, guild_data, db_name=DBModel.guilds)

        try:
            func = inter.edit_original_message
        except AttributeError:
            try:
                func = inter.response.edit_message
            except AttributeError:
                try:
                    func = inter.store_message.edit
                except AttributeError:
                    func = inter.send

        await func(
            embed=disnake.Embed(
                color=self.bot.get_color(guild.me),
                description="**音楽リクエストチャンネルが正常にリセットされました。**"
            ), components=[]
        )

        try:
            player: LavalinkPlayer = bot.music.players[guild.id]
        except KeyError:
            pass
        else:
            player.static = False
            player.message = None
            player.text_channel = channel_inter
            player.process_hint()
            await player.invoke_np(force=True)

        try:
            if delete_channel == "はい":
                await channel.delete(reason=f"プレイヤーが {inter.author} によってリセットされました")

            elif original_message:
                await original_message.edit(
                    content=f"音楽リクエストチャンネルがメンバーによってリセットされました {inter.author.mention}.",
                    embed=None, components=[
                        disnake.ui.Button(label="このチャンネルを再設定", emoji="💠",
                                          custom_id="musicplayer_request_channel")
                    ]
                )
                await original_message.thread.edit(archived=True, reason=f"プレイヤーが {inter.author} によってリセットされました。")
        except Exception as e:
            traceback.print_exc()
            raise GenericError(
                "**音楽リクエストチャンネルはデータベースからリセットされましたが、処理中にエラーが発生しました:** "
                f"```py\n{repr(e)}```"
            )

    djrole_cd = commands.CooldownMapping.from_cooldown(1, 7, commands.BucketType.guild)
    djrole_mc =commands.MaxConcurrency(1, per=commands.BucketType.guild, wait=False)

    @commands.has_guild_permissions(manage_guild=True)
    @commands.command(name="adddjrole",description="サーバーのDJリストにロールを追加します。",
                      usage="{prefix}{cmd} [id|名前|@ロール]\n例: {prefix}{cmd} @ロール", cooldown=djrole_cd, max_concurrency=djrole_mc)
    async def add_dj_role_legacy(self, ctx: CustomContext, *, role: disnake.Role):
        await self.add_dj_role.callback(self=self, interaction=ctx, role=role)

    @commands.slash_command(
        description=f"{desc_prefix}サーバーのDJリストにロールを追加します。",
        default_member_permissions=disnake.Permissions(manage_guild=True), cooldown=djrole_cd, max_concurrency=djrole_mc
    )
    @commands.contexts(guild=True)
    async def add_dj_role(
            self,
            interaction: disnake.ApplicationCommandInteraction,
            role: disnake.Role = commands.Param(name="role", description="ロール")
    ):

        inter, bot = await select_bot_pool(interaction)
        guild = bot.get_guild(inter.guild_id) or inter.guild
        role = guild.get_role(role.id)

        if role == guild.default_role:
            await inter.send("このロールは追加できません。", ephemeral=True)
            return

        guild_data = await bot.get_data(inter.guild_id, db_name=DBModel.guilds)

        if str(role.id) in guild_data['djroles']:
            await inter.send(f"ロール {role.mention} は既にDJリストに含まれています", ephemeral=True)
            return

        guild_data['djroles'].append(str(role.id))

        await bot.update_data(guild.id, guild_data, db_name=DBModel.guilds)

        await inter.send(f"ロール {role.mention} がDJリストに追加されました。", ephemeral=True)

    @commands.has_guild_permissions(manage_guild=True)
    @commands.command(name="removedjrole", description="サーバーのDJリストからロールを削除します。",
                      usage="{prefix}{cmd} [id|名前|@ロール]\n例: {prefix}{cmd} @ロール",
                      cooldown=djrole_cd, max_concurrency=djrole_mc)
    async def remove_dj_role_legacy(self, ctx: CustomContext, *, role: disnake.Role):
        await self.remove_dj_role.callback(self=self, interaction=ctx, role=role)

    @commands.slash_command(
        description=f"{desc_prefix}サーバーのDJリストからロールを削除します。",
        default_member_permissions=disnake.Permissions(manage_guild=True), cooldown=djrole_cd, max_concurrency=djrole_mc
    )
    @commands.contexts(guild=True)
    async def remove_dj_role(
            self,
            interaction: disnake.ApplicationCommandInteraction,
            role: disnake.Role = commands.Param(name="role", description="ロール")
    ):

        inter, bot = await select_bot_pool(interaction)

        if not bot:
            return

        guild_data = await bot.get_data(inter.guild_id, db_name=DBModel.guilds)

        if not guild_data['djroles']:

            await inter.send("DJリストにロールがありません。", ephemeral=True)
            return

        guild = bot.get_guild(inter.guild_id) or inter.guild
        role = guild.get_role(role.id)

        if str(role.id) not in guild_data['djroles']:
            await inter.send(f"ロール {role.mention} はDJリストに含まれていません\n\n" + "ロール:\n" +
                                              " ".join(f"<#{r}>" for r in guild_data['djroles']), ephemeral=True)
            return

        guild_data['djroles'].remove(str(role.id))

        await bot.update_data(guild.id, guild_data, db_name=DBModel.guilds)

        await inter.send(f"ロール {role.mention} がDJリストから削除されました。", ephemeral=True)

    skin_cd = commands.CooldownMapping.from_cooldown(1, 20, commands.BucketType.guild)
    skin_mc =commands.MaxConcurrency(1, per=commands.BucketType.member, wait=False)

    @commands.has_guild_permissions(manage_guild=True)
    @commands.command(description="プレイヤーの外観/スキンを変更します。", name="changeskin", aliases=["skin", "skins"],
                      cooldown=skin_cd, max_concurrency=skin_mc)
    async def change_skin_legacy(self, ctx: CustomContext):

        await self.change_skin.callback(self=self, interaction=ctx)

    @commands.slash_command(
        description=f"{desc_prefix}プレイヤーの外観/スキンを変更します。", cooldown=skin_cd, max_concurrency=skin_mc,
        default_member_permissions=disnake.Permissions(manage_guild=True)
    )
    @commands.contexts(guild=True)
    async def change_skin(self, interaction: disnake.ApplicationCommandInteraction):

        inter, bot = await select_bot_pool(interaction, return_new=True)

        if not bot:
            return

        skin_list = [s for s in bot.player_skins if s not in bot.config["IGNORE_SKINS"].split()]
        static_skin_list = [s for s in bot.player_static_skins if s not in bot.config["IGNORE_STATIC_SKINS"].split()]

        await inter.response.defer(ephemeral=True)

        guild = bot.get_guild(inter.guild_id) or inter.guild

        add_skin_prefix = (lambda d: [f"> custom_skin: {i}" for i in d.keys()])

        guild_data = await bot.get_data(inter.guild_id, db_name=DBModel.guilds)

        global_data = await bot.get_global_data(guild.id, db_name=DBModel.guilds)

        global_mode = global_data["global_skin"]

        selected = guild_data["player_controller"]["skin"] or bot.pool.default_skin
        static_selected = guild_data["player_controller"]["static_skin"] or bot.pool.default_static_skin

        global_selected = global_data["player_skin"] or bot.pool.default_skin
        global_static_selected = global_data["player_skin_static"] or bot.pool.default_static_skin

        skins_opts = [disnake.SelectOption(emoji="💠" if s.startswith("> custom_skin: ") else "🎨", label=f"通常モード: {s.replace('> custom_skin: ', '')}", value=s, **{"default": True, "description": "現在のスキン"} if selected == s else {}) for s in skin_list + add_skin_prefix(global_data["custom_skins"])]
        static_skins_opts = [disnake.SelectOption(emoji="💠" if s.startswith("> custom_skin: ") else "🎨", label=f"曲リクエスト: {s.replace('> custom_skin: ', '')}", value=s, **{"default": True, "description": "現在のスキン"} if static_selected == s else {}) for s in static_skin_list + add_skin_prefix(global_data["custom_skins_static"])]

        global_skins_opts = [disnake.SelectOption(emoji="💠" if s.startswith("> custom_skin: ") else "🎨", label=f"通常モード: {s.replace('> custom_skin: ', '')}", value=s, **{"default": True, "description": "現在のスキン"} if global_selected == s else {}) for s in skin_list + add_skin_prefix(global_data["custom_skins"])]
        global_static_skins_opts = [disnake.SelectOption(emoji="💠" if s.startswith("> custom_skin: ") else "🎨", label=f"曲リクエスト: {s.replace('> custom_skin: ', '')}", value=s, **{"default": True, "description": "現在のスキン"} if global_static_selected == s else {}) for s in static_skin_list + add_skin_prefix(global_data["custom_skins_static"])]

        embed = disnake.Embed(
            description="```ansi\n[31;1m通常モード:[0m``` " + ", ".join(f"[`[{s}]`]({bot.player_skins[s].preview})" for s in skin_list) + "\n\n" 
                        "```ansi\n[33;1m固定モード（曲リクエスト）:[0m``` " + ", ".join(f"[`[{s}]`]({bot.player_static_skins[s].preview})" for s in static_skin_list) +
                        "\n\n`注意: グローバルモードでは、スキンはすべてのボットにグローバルに適用されます。`",
            colour=bot.get_color(guild.me)
        ).set_image("https://cdn.discordapp.com/attachments/554468640942981147/1082887587770937455/rainbow_bar2.gif")

        try:
            if bot.user.id != self.bot.user.id:
                embed.set_footer(text=f"選択したボット: {bot.user.display_name}", icon_url=bot.user.display_avatar.url)
        except AttributeError:
            pass

        select_view = SkinSelector(inter, embed, skins_opts, static_skins_opts, global_skins_opts, global_static_skins_opts, global_mode)

        try:
            func = inter.store_message.edit
        except Exception:
            try:
                func = inter.edit_original_message
            except AttributeError:
                func = inter.send

        msg = await func(
            embed=embed,
            view=select_view
        )

        await select_view.wait()

        if select_view.skin_selected is None:
            await select_view.interaction.response.edit_message(
                view=None,
                embed=disnake.Embed(description="**リクエストがキャンセルされました。**", colour=bot.get_color(guild.me))
            )
            return

        if not select_view.interaction:
            try:
                msg = await inter.original_message()
            except AttributeError:
                pass
            for c in select_view.children:
                c.disabled = True
            await msg.edit(view=select_view)
            return

        update_inter(interaction, select_view.interaction)

        inter = select_view.interaction

        await inter.response.defer()

        try:
            global_data.update({"global_skin": select_view.global_mode})
        except Exception:
            pass

        changed_skins_txt = ""

        if select_view.global_mode:
            try:
                global_data.update(
                    {
                        "player_skin": select_view.skin_selected,
                        "player_skin_static": select_view.static_skin_selected
                    }
                )
            except Exception:
                pass
            else:
                await bot.update_global_data(inter.guild_id, global_data, db_name=DBModel.guilds)

            if global_selected != select_view.skin_selected:
                try:
                    changed_skins_txt += f"Global - 通常モード: [`{select_view.skin_selected}`]({self.bot.player_skins[select_view.skin_selected].preview})\n"
                except Exception:
                    changed_skins_txt += f"Global - 通常モード: `{select_view.skin_selected.replace('> custom_skin: ', '[custom skin]: ')}`\n"

            if global_static_selected != select_view.static_skin_selected:
                try:
                    changed_skins_txt += f"グローバル - 曲リクエスト: [`{select_view.static_skin_selected}`]({self.bot.player_static_skins[select_view.static_skin_selected].preview})\n"
                except Exception:
                    changed_skins_txt += f"グローバル - 曲リクエスト: `{select_view.static_skin_selected.replace('> custom_skin: ', '[custom skin]: ')}`\n"

        else:
            guild_data["player_controller"]["skin"] = select_view.skin_selected
            guild_data["player_controller"]["static_skin"] = select_view.static_skin_selected
            await bot.update_data(inter.guild_id, guild_data, db_name=DBModel.guilds)

            if selected != select_view.skin_selected:
                try:
                    changed_skins_txt += f"通常モード: [`{select_view.skin_selected}`]({self.bot.player_skins[select_view.skin_selected].preview})\n"
                except Exception:
                    changed_skins_txt += f"通常モード: `{select_view.skin_selected.replace('> custom_skin: ', '[custom skin]: ')}`\n"

            if static_selected != select_view.static_skin_selected:
                try:
                    changed_skins_txt += f"Song Request: [`{select_view.static_skin_selected}`]({self.bot.player_static_skins[select_view.static_skin_selected].preview})\n"
                except Exception:
                    changed_skins_txt += f"Song Request: `{select_view.static_skin_selected.replace('> custom_skin: ', '[custom skin]: ')}`\n"

        if global_mode != select_view.global_mode:
            changed_skins_txt += "グローバルスキン: `" + ("有効" if select_view.global_mode else "無効") + "`\n"

        if not changed_skins_txt:
            txt = "**スキン設定に変更はありませんでした...**"
        else:
            txt = f"**サーバーのプレイヤースキンが正常に変更されました。**\n{changed_skins_txt}"

        kwargs = {
            "embed": disnake.Embed(
                description=txt,
                color=bot.get_color(guild.me)
            ).set_footer(text=f"{bot.user} - [{bot.user.id}]", icon_url=bot.user.display_avatar.with_format("png").url)
        }

        if isinstance(inter, CustomContext):
            await msg.edit(view=None, **kwargs)
        elif inter.response.is_done():
            await inter.edit_original_message(view=None, **kwargs)
        else:
            await inter.send(ephemeral=True, **kwargs)

        for b in self.bot.pool.get_guild_bots(interaction.guild_id):

            try:
                player: LavalinkPlayer = b.music.players[inter.guild_id]
            except KeyError:
                continue

            last_skin = str(player.skin)
            last_static_skin = str(player.skin_static)

            if player.static:

                if select_view.static_skin_selected == last_static_skin:
                    continue

            elif select_view.skin_selected == last_skin:
                continue

            try:
                await player.destroy_message()
            except:
                traceback.print_exc()

            player.skin = select_view.skin_selected
            player.skin_static = select_view.static_skin_selected

            for n, s in global_data["custom_skins"].items():
                if isinstance(s, str):
                    global_data["custom_skins"][n] = pickle.loads(b64decode(s))

            for n, s in global_data["custom_skins_static"].items():
                if isinstance(s, str):
                    global_data["custom_skins_static"][n] = pickle.loads(b64decode(s))

            player.custom_skin_data = global_data["custom_skins"]
            player.custom_skin_static_data = global_data["custom_skins_static"]
            player.setup_features()

            player.setup_hints()
            player.process_hint()
            player.set_command_log(text=f"{inter.author.mention} プレイヤーのスキンを変更しました。", emoji="🎨")

            try:
                if player.controller_mode and not [m for m in player.guild.me.voice.channel.members if not m.bot]:
                    player.start_auto_skip()
            except Exception:
                traceback.print_exc()

            await player.invoke_np(force=True)
            await asyncio.sleep(1.5)

    @commands.cooldown(2, 10, commands.BucketType.member)
    @commands.has_guild_permissions(manage_channels=True)
    @pool_command(aliases=["la"], description="RPC経由で一緒に聴く招待を有効にする"
                                                                "（システムはテスト中）")
    async def listenalong(self, ctx: CustomContext):

        try:
            bot = ctx.music_bot
            guild = ctx.music_guild
        except AttributeError:
            bot = ctx.bot
            guild = bot.get_guild(ctx.guild_id)

        #if not guild.me.guild_permissions.create_instant_invite:
        #    raise GenericError(f"**{bot.user.mention} não possui permissão de criar convites instantâneos...**")

        if not ctx.author.voice:
            raise NoVoice()

        await ctx.reply(
            embed=disnake.Embed(
                description=f"**チャンネル {ctx.author.voice.channel.mention} で招待を作成し、"
                            f"「ゲストとして参加」オプションをチェックしてから、下のボタンをクリックして招待リンクを送信してください。**\n\n"
                            f"注意！このオプションがない場合、この機能はサーバーで利用できないことを意味します。"
                            f"ボタンを使用するメンバーに永続的なアクセスを与えたり、権限の問題を回避するために続行することはお勧めしません。"
            ).set_image(url="https://cdn.discordapp.com/attachments/554468640942981147/1108943648508366868/image.png").
            set_footer(text="注意: 有効期限、使用回数制限、または1人のユーザーのみ使用可能などの制限のない招待を作成してください。"),
            components=[disnake.ui.Button(label="招待を送信", custom_id=f"listen_along_{ctx.author.id}")],
            fail_if_not_exists=False
        )

    @commands.Cog.listener("on_button_click")
    async def send_listen_along_invite(self, inter: disnake.MessageInteraction):

        if not inter.data.custom_id.startswith("listen_along_"):
            return

        if not inter.data.custom_id.endswith(str(inter.author.id)):
            return await inter.send("**このボタンは使用できません。**", ephemeral=True)

        if not inter.author.voice.channel:
            return await inter.send("**招待を送信するにはボイスチャンネルに参加している必要があります。**", ephemeral=True)

        await inter.response.send_modal(
            title="一緒に聴く招待",
            custom_id="listen_along_modal",
            components=[
                disnake.ui.TextInput(
                    style=disnake.TextInputStyle.short,
                    label="下のフィールドに招待を貼り付けてください:",
                    custom_id="invite_url",
                    min_length=25,
                    max_length=36,
                    required=True,
                ),
            ]
        )

    @commands.Cog.listener("on_modal_submit")
    async def listen_along_modal(self, inter: disnake.ModalInteraction):

        if inter.data.custom_id != "listen_along_modal":
            return

        if not inter.author.voice.channel:
            return await inter.send("**招待を送信するにはボイスチャンネルに参加している必要があります。**", ephemeral=True)

        bucket = self.invite_cooldown.get_bucket(inter)
        retry_after = bucket.update_rate_limit()

        if retry_after:
            return await inter.send("**招待を送信するには {} 待つ必要があります**".format(time_format(int(retry_after) * 1000, use_names=True)), ephemeral=True)

        await inter.response.defer(ephemeral=True)

        try:
            invite = await self.bot.fetch_invite(inter.text_values['invite_url'].strip(), with_expiration=True)
        except disnake.NotFound:
            return await inter.edit_original_message("無効なリンクまたは招待が存在しない/期限切れです")

        if invite.max_uses:
            return await inter.edit_original_message("招待には最大使用回数が設定されています")

        if invite.target_user:
            return await inter.edit_original_message("招待は1人のユーザーのみ使用可能に設定することはできません。")

        channel = None

        for bot in self.bot.pool.get_guild_bots(inter.guild_id):

            channel = bot.get_channel(invite.channel.id)

            if not channel:
                continue

            if not isinstance(channel, disnake.VoiceChannel):
                return await inter.edit_original_message("**この機能はボイスチャンネルでのみ動作します。**")

            break

        if not channel:
            return await inter.edit_original_message("**指定された招待のサーバーに互換性のあるボットが追加されていません。**")

        global_data = await self.bot.get_global_data(inter.guild_id, db_name=DBModel.guilds)

        if len(global_data["listen_along_invites"]) > 4:
            return await inter.edit_original_message(
                embed=disnake.Embed(
                    description="**現在のサーバーで招待制限を超えました。サーバーから以下の招待の少なくとも1つを削除してください:** ```ansi\n" +
                                ", ".join(f"[31;1m{c}[0m" for c in global_data["listen_along_invites"]) + "```",
                )
            )

        global_data["listen_along_invites"][str(channel.id)] = invite.url

        await self.bot.update_global_data(inter.guild_id, global_data, db_name=DBModel.guilds)

        await inter.edit_original_message(
            f"**リンク {invite} がRPC経由で送信されるように正常に有効化/更新されました "
            f"（チャンネル {inter.author.voice.channel.mention} でアクティブなプレイヤーがある場合）。**\n"
            f"`注意: ステータスに表示したいがRPCアプリを持っていない場合は、/rich_presenceコマンドを使用して詳細を確認してください。`"
        )

        for bot in self.bot.pool.get_guild_bots(inter.guild_id):

            try:
                p = bot.music.players[inter.guild_id]
            except KeyError:
                continue

            if p.guild.me.voice.channel == inter.author.voice.channel:
                p.listen_along_invite = invite.url
                await p.process_rpc()
                await p.process_save_queue()

    @commands.Cog.listener("on_modal_submit")
    async def rpc_create_modal(self, inter: disnake.ModalInteraction):

        if inter.data.custom_id != "rpc_token_create":
            return

        await inter.response.defer(ephemeral=True)

        data = await self.bot.get_global_data(inter.author.id, db_name=DBModel.users)

        if inter.text_values["token_input"] == data["token"]:
            await inter.send("トークンは現在のトークンと同じです！", ephemeral=True)
            return

        await self.bot.get_cog("RPCCog").close_presence(inter)

        data["token"] = inter.text_values["token_input"]

        await self.bot.update_global_data(id_=inter.author.id, data=data, db_name=DBModel.users)

        await inter.edit_original_message(f"トークンが正常にインポート/編集されました！\n"
                                          f"注意: RPCアプリでトークンを追加/更新してください。")

    @commands.cooldown(1, 5, commands.BucketType.user)
    @commands.command(
        name="nodeinfo",
        aliases=["llservers", "ll"],
        description="音楽サーバーの情報を表示します。"
    )
    async def nodeinfo_legacy(self, ctx: CustomContext):
        await self.nodeinfo.callback(self=self, interaction=ctx)

    @commands.cooldown(1, 5, commands.BucketType.user)
    @commands.slash_command(
        description=f"{desc_prefix}音楽サーバー（Lavalinkサーバー）の情報を表示します。"
    )
    @commands.contexts(guild=True)
    async def nodeinfo(self, interaction: disnake.ApplicationCommandInteraction):

        inter, bot = await select_bot_pool(interaction, return_new=True)

        if not bot:
            return

        guild = bot.get_guild(inter.guild_id)

        color = bot.get_color(guild.me if guild else None)

        embeds = []

        if not bot.music.nodes:
            raise GenericError("**音楽サーバーがありません。**")

        failed_nodes = set()

        available_nodes = []

        for identifier, node in bot.music.nodes.items():

            if not node.stats or not node.is_available:
                failed_nodes.add(node.identifier)
            else:
                available_nodes.append([identifier, node])


        for page in disnake.utils.as_chunks(available_nodes, 6):

            em = disnake.Embed(color=color, title="音楽サーバー:")

            for identifier, node in page:

                try:
                    current_player = node.players[inter.guild_id]
                except KeyError:
                    current_player = None

                txt = f"リージョン: `{node.region.title()}`\n"

                used = humanize.naturalsize(node.stats.memory_used)
                total = humanize.naturalsize(node.stats.memory_allocated)
                free = humanize.naturalsize(node.stats.memory_free)
                cpu_cores = node.stats.cpu_cores
                cpu_usage = f"{node.stats.lavalink_load * 100:.2f}"
                started = node.stats.players

                txt += f'RAM: `{used}/{free}`\n' \
                       f'RAM合計: `{total}`\n' \
                       f'CPUコア数: `{cpu_cores}`\n' \
                       f'CPU使用率: `{cpu_usage}%`\n' \
                       f'Lavalinkバージョン: `v{node.version}`\n' \
                       f'Uptime: <t:{int((disnake.utils.utcnow() - datetime.timedelta(milliseconds=node.stats.uptime)).timestamp())}:R>\n'

                if started:
                    txt += "Players: "
                    players = node.stats.playing_players
                    idle = started - players
                    if players:
                        txt += f'`[▶️{players}]`' + (" " if idle else "")
                    if idle:
                        txt += f'`[💤{idle}]`'

                    txt += "\n"

                if node.website:
                    txt += f'[`サーバーのWebサイト`]({node.website})\n'

                status = "🌟" if current_player else "✅"

                em.add_field(name=f'**{identifier}** `{status}`', value=txt)

            em.set_footer(text=f"{bot.user} - [{bot.user.id}]", icon_url=bot.user.display_avatar.with_format("png").url)

            if failed_nodes:
                em.add_field(name="**失敗したサーバー** `❌`",
                             value=f"```ansi\n[31;1m" + "\n".join(failed_nodes) + "[0m\n```", inline=False)

            embeds.append(em)

        kwargs = {}

        msg = None

        if len(embeds) > 1:
            kwargs["view"] = EmbedPaginatorInteraction(inter.author, embeds)

        if isinstance(inter, CustomContext):
            msg = await inter.send(embed=embeds[0], **kwargs)
        elif isinstance(inter, disnake.MessageInteraction):
            await inter.response.edit_message(embed=embeds[0], **kwargs)
        else:
            msg = await inter.send(embed=embeds[0], **kwargs)

        if kwargs.get("view"):
            await kwargs["view"].wait()
            for c in kwargs["view"].children:
                c.disabled = True
            if kwargs["view"].inter:
                await kwargs["view"].inter.response.edit_message(view=kwargs["view"])
            elif msg or isinstance(inter, CustomContext):
                await msg.edit(view=kwargs["view"])
            else:
                await inter.edit_original_message(view=kwargs["view"])

    customskin_cd = commands.CooldownMapping.from_cooldown(1, 10, commands.BucketType.guild)
    customskin__mc =commands.MaxConcurrency(1, per=commands.BucketType.guild, wait=False)

    @commands.has_guild_permissions(administrator=True)
    @commands.command(name="customskin", aliases=["setskin", "cskin", "cs", "ss"],
                      description="音楽プレイヤーで使用する独自のスキン/テンプレートを作成します。",
                      cooldown=customskin_cd, max_concurrency=customskin__mc)
    async def customskin_legacy(self, ctx: CustomContext):
        await self.custom_skin.callback(self=self, inter=ctx)

    @commands.slash_command(cooldown=customskin_cd, max_concurrency=customskin__mc,
                            description=f"{desc_prefix}音楽プレイヤー用の独自のスキン/テンプレートを作成します。",
                            default_member_permissions=disnake.Permissions(administrator=True))
    @commands.contexts(guild=True)
    async def custom_skin(self, inter: disnake.ApplicationCommandInteraction):

        inter, bot = await select_bot_pool(inter, return_new=True)

        if not bot:
            return

        await inter.response.defer()

        global_data = await bot.get_global_data(inter.guild_id, db_name=DBModel.guilds)

        view = SkinEditorMenu(inter, bot, guild=bot.get_guild(inter.guild_id), global_data=global_data)

        if isinstance(inter, disnake.MessageInteraction):
            func = inter.edit_original_message
        else:
            func = inter.send
        view.message = await func(view=view, **view.build_embeds())
        await view.wait()

    @commands.Cog.listener("on_button_click")
    async def editor_placeholders(self, inter: disnake.MessageInteraction):

        if inter.data.custom_id != "skin_editor_placeholders" or not inter.guild:
            return

        await inter.send(
            ephemeral=True,
            embed=disnake.Embed(
                color=self.bot.get_color(inter.guild.me),
                description="### カスタムスキン用のプレースホルダー:\n```ansi\n"
                            "[34;1m{track.title}[0m -> 曲名\n"
                            "[34;1m{track.title_25}[0m -> 曲名 (最大25文字)\n"
                            "[34;1m{track.title_42}[0m -> 曲名 (最大42文字)\n"
                            "[34;1m{track.title_58}[0m -> 曲名 (最大58文字)\n"
                            "[34;1m{track.url}[0m -> 曲のリンク\n"
                            "[34;1m{track.author}[0m -> アップローダー/アーティスト名\n"
                            "[34;1m{track.duration}[0m -> 曲の長さ/再生時間\n"
                            "[34;1m{track.thumb}[0m -> 曲のサムネイル/アートワークリンク\n"
                            "[34;1m{playlist.name}[0m -> 曲の元プレイリスト名\n"
                            "[34;1m{playlist.url}[0m -> 曲の元プレイリストのリンク/URL\n"
                            "[34;1m{player.loop.mode}[0m -> プレイヤーのリピートモード\n"
                            "[34;1m{player.queue.size}[0m -> キュー内の曲数\n"
                            "[34;1m{player.volume}[0m -> プレイヤーの音量\n"
                            "[34;1m{player.autoplay}[0m -> 自動再生（有効/無効）\n"
                            "[34;1m{player.nightcore}[0m -> Nightcoreエフェクト（有効/無効）\n"
                            "[34;1m{player.hint}[0m -> プレイヤーの使用ヒント\n"
                            "[34;1m{player.log.text}[0m -> プレイヤーログ\n"
                            "[34;1m{player.log.emoji}[0m -> プレイヤーログの絵文字\n"
                            "[34;1m{requester.global_name}[0m -> 曲をリクエストしたメンバーのグローバル名\n"
                            "[34;1m{requester.display_name}[0m -> 曲をリクエストしたメンバーの表示名\n"
                            "[34;1m{requester.mention}[0m -> 曲をリクエストしたメンバーのメンション\n"
                            "[34;1m{requester.avatar}[0m -> 曲をリクエストしたメンバーのアバターリンク\n"
                            "[34;1m{guild.color}[0m -> サーバーでのボットの最高ロールの色\n"
                            "[34;1m{guild.icon}[0m -> サーバーアイコンのリンク\n"
                            "[34;1m{guild.name}[0m -> サーバー名\n"
                            "[34;1m{guild.id}[0m -> サーバーID\n"
                            "\x1b[34;1m{queue_format}\x1b[0m -> フォーマット済みのキュー曲（スタイルを変更したい場合は"
                            "プレースホルダー設定ボタンを使用）\n"
                            "\x1b[34;1m{track.number}\x1b[0m -> キュー内の曲の位置番号（プレースホルダー "
                            "\x1b[31;1m{queue_format}\x1b[0m と一緒に機能）```"
            )
        )

class RPCCog(commands.Cog):

    emoji = "🔧"
    name = "設定"
    desc_prefix = f"[{emoji} {name}] | "

    def __init__(self, bot: BotCore):
        self.bot = bot
        self.voice_regions= {
            "brazil": "🇧🇷",
            "hongkong": "🇭🇰",
            "india": "🇮🇳",
            "japan": "🇯🇵",
            "rotterdam": "🇳🇱",
            "russia": "🇷🇺",
            "singapore": "🇸🇬",
            "southafrica": "🇿🇦",
            "sydney": "🇦🇺",
            "us-central": "🇺🇸",
            "us-east": "🇺🇸",
            "us-west": "🇺🇸",
            "us-south": "🇺🇸",
        }

    @commands.max_concurrency(1, commands.BucketType.guild)
    @commands.cooldown(1,  120, commands.BucketType.guild)
    @commands.has_permissions(manage_channels=True)
    @commands.command(
        description="ステージチャンネルのリージョンを変更"
    )
    async def stageregion(self, ctx: CustomContext):

        if not isinstance(ctx.author.voice.channel, disnake.StageChannel):
            ctx.command.reset_cooldown(ctx)
            raise GenericError("**このコマンドを使用するにはステージチャンネルに接続している必要があります。**")

        bot: Optional[BotCore] = None

        for b in self.bot.pool.get_guild_bots(ctx.guild_id):
            if not (bot_member:= ctx.guild.get_member(b.user.id)):
                continue
            if ctx.author.voice.channel.permissions_for(bot_member).manage_channels:
                bot = b
                break

        if not bot:
            ctx.command.reset_cooldown(ctx)
            raise GenericError("**サーバーにチャンネル管理権限を持つボットがいません**")

        vc = ctx.author.voice.channel

        view = ButtonInteraction(
            user=ctx.author,
            buttons=[disnake.ui.Button(label=k, custom_id=k, emoji=v) for k, v in self.voice_regions.items() if k != vc.rtc_region]
        )

        color = self.bot.get_color(ctx.guild.me)

        msg = await ctx.send(
            embed=disnake.Embed(description="### 以下からリージョンを選択してください:", color=color),
            view=view,
        )

        await view.wait()

        if view.inter:
            ctx.inter = view.inter

        try:
            func = view.inter.edit_original_response
            await view.inter.response.defer()
        except AttributeError:
            func = msg.edit

        if not view.selected:
            await func(
                embed=disnake.Embed(
                    color=color,
                    description="### 操作がキャンセルされました！"
                ), view=None
            )
            return

        await vc.edit(rtc_region=view.selected, reason=f"リージョン変更者: {ctx.author.name} [{ctx.author.id}]")

        await func(
            embed=disnake.Embed(
                color=color,
                description=f"**チャンネルのリージョン {vc.mention} が正常に変更されました:\n"
                            f"{view.selected}**"
            ), view=None
        )

    rpc_cd = commands.CooldownMapping.from_cooldown(1, 30, commands.BucketType.user)

    @commands.command(description="ステータスのRich Presenceシステムを有効/無効にします。",
                      name="richpresence", aliases=["rich_presence", "rpc"], cooldown=rpc_cd)
    async def rich_presence_legacy(self, ctx: CustomContext):

        await self.rich_presence.callback(self=self, inter=ctx)

    @commands.slash_command(
        description=f"{desc_prefix}ステータスのRich Presenceシステムを有効/無効にします。", cooldown=rpc_cd
    )
    @commands.contexts(guild=True)
    async def rich_presence(self, inter: disnake.ApplicationCommandInteraction):

        if not self.bot.config["ENABLE_RPC_COMMAND"] and not any([await b.is_owner(inter.author) for b in self.bot.pool.get_guild_bots(inter.guild_id)]):
            raise GenericError("**このコマンドは私の設定で無効になっています...**\n"
                               "私の開発者のみがこのコマンドを公開で有効にできます。")

        if not self.bot.config["RPC_PUBLIC_URL"] and not self.bot.config["RPC_SERVER"]:
            raise GenericError("**RPC_SERVERがENV/ENVIRONMENTS（または.envファイル）に設定されていません**")

        components = []

        embed = disnake.Embed(
            color=self.bot.get_color(),
            description="**RPC経由で聴いている曲を表示するためのアプリの使用ミニガイド:\n\n"
                        "アプリ（musicbot_rpc.zip）をダウンロード "
                        "[こちら](https://github.com/zRitsu/Discord-MusicBot-RPC/releases).\n\n"
                        "musicbot_rpc.zipを解凍し、フォルダ内のmusicbot_rpcを開いてください。" \
                        "以下のWebSocketリンクをアプリに追加してください（タブ: Socket Settings）:** ```ansi\n" \
                        f"{(self.bot.config['RPC_PUBLIC_URL'] or self.bot.config['RPC_SERVER']).replace('$PORT', os.environ.get('PORT', '80'))}```"
        )

        embed.set_footer(text="注意: 現在Windows上のDiscordデスクトップでのみ動作し、モバイルやDiscord Webでは動作しません。")

        if self.bot.config["ENABLE_RPC_AUTH"]:

            embed.description += "\n**RPCアクセスを有効にするにはトークンを作成/生成/インポートする必要があります " \
                                 "（以下のボタンを確認してください）。トークンをコピーしてアプリ（タブ: Socket Settings）で" \
                                 "「トークンを貼り付け」ボタンをクリックしてください。**"

            components.extend(
                [
                    disnake.ui.Button(label="トークンを作成/リセット", custom_id=f"rpc_gen.{inter.author.id}", emoji="🔑",
                                      row=0),
                    disnake.ui.Button(label="トークンをインポート/編集/表示", custom_id=f"rpc_create.{inter.author.id}",
                                      emoji="✍️", row=0),
                    disnake.ui.Button(label="トークンを削除（無効化）", custom_id=f"rpc_remove.{inter.author.id}",
                                      emoji="♻️", row=1),
                ]
            )

        embed.description += "\n\n**あとは「Presenceを開始」ボタンをクリックして、互換性のあるボットで音楽を聴くだけです。**"

        embed.set_author(
            name=f"{inter.author.display_name}#{inter.author.discriminator} - [ {inter.author.id} ]",
            icon_url=inter.author.display_avatar.with_static_format("png").url
        )

        if isinstance(inter, CustomContext):
            components.append(
                disnake.ui.Button(label="閉じる", custom_id=f"rpc_close.{inter.author.id}", emoji="❌", row=1),
            )

        await inter.send(
            embed=embed,
            components=components,
            ephemeral=True
        )

    @commands.Cog.listener("on_button_click")
    async def rpc_button_event(self, inter: disnake.MessageInteraction):

        if not inter.data.custom_id.startswith("rpc_"):
            return

        button_id, user_id = inter.data.custom_id.split(".")

        if user_id != str(inter.author.id):
            await inter.send(f"<@{user_id}> のみがメッセージのボタンを使用できます！", ephemeral=True)
            return

        if button_id == "rpc_gen":
            await inter.response.defer()

            data = await self.bot.get_global_data(id_=user_id, db_name=DBModel.users)

            if data["token"]:
                await self.close_presence(inter)

            data["token"] = "".join(random.choice(string.ascii_letters + string.digits) for i in range(50))
            await self.bot.update_global_data(id_=user_id, data=data, db_name=DBModel.users)
            msg = f"RPCアプリ（Rich Presence）で使用するトークンが正常に生成されました！\n\n" \
                  f"`生成されたトークン:` ||{data['token']}||"

        elif button_id == "rpc_create":

            kwargs = {}

            try:

                data = await self.bot.get_global_data(id_=user_id, db_name=DBModel.users)

                if len(data["token"]) == 50:
                    kwargs["value"] = data["token"]
            except:
                pass

            await inter.response.send_modal(
                title="トークンをインポート",
                custom_id="rpc_token_create",
                components=[
                    disnake.ui.TextInput(
                        style=disnake.TextInputStyle.short,
                        label="以下のフィールドにトークンを貼り付けてください:",
                        placeholder="注意: セキュリティ上の理由から、個人のパスワードをここに入力しないでください！",
                        custom_id="token_input",
                        min_length=50,
                        max_length=50,
                        required=True,
                        **kwargs
                    ),
                ]
            )

            if not inter.message.flags.ephemeral:
                await inter.message.delete()

            return

        elif button_id == "rpc_remove":

            await inter.response.defer()

            await self.close_presence(inter)

            data = await self.bot.get_global_data(id_=user_id, db_name=DBModel.users)

            data["token"] = ""
            await self.bot.update_global_data(id_=user_id, data=data, db_name=DBModel.users)
            msg = "トークンが正常に削除されました！\n" \
                  "RPCシステムがあなたのユーザーで無効になりました。"

        else: # button_id == "rpc_close"
            await inter.message.delete()
            return

        if inter.message.flags.ephemeral:
            await inter.edit_original_message(content=msg, embeds=[], components=[])
        else:
            await inter.send(f"{inter.author.mention}: {msg}", embeds=[], components=[], ephemeral=True)
            await inter.message.delete()

    async def close_presence(self, inter: Union[disnake.MessageInteraction, disnake.ModalInteraction]):

        for b in self.bot.pool.get_guild_bots(inter.guild_id):
            try:
                player: LavalinkPlayer = b.music.players[inter.guild_id]
            except KeyError:
                continue

            try:
                if inter.author.id not in player.guild.me.voice.channel.voice_states:
                    continue
            except AttributeError:
                continue

            stats = {
                "op": "close",
                "bot_id": self.bot.user.id,
                "bot_name": str(self.bot.user),
                "thumb": self.bot.user.display_avatar.replace(size=512, static_format="png").url,
            }

            await player._send_rpc_data([inter.author.id], stats)

def setup(bot: BotCore):

    bot.add_cog(MusicSettings(bot))
    bot.add_cog(RPCCog(bot))

