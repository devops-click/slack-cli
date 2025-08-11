#!/usr/bin/env python3
import argparse
import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path

import requests
from rich.console import Console
from rich.progress import BarColumn, Progress, TextColumn, TimeRemainingColumn
from rich.table import Table
from slack_sdk import WebClient
from slack_sdk.errors import SlackApiError
from tabulate import tabulate


def to_readable(ts):
    """Converte unix timestamp em string legível."""
    try:
        if ts is None or ts == "-":
            return "-"
        return datetime.fromtimestamp(int(ts)).strftime("%Y-%m-%d %H:%M:%S")
    except Exception:
        return str(ts)


# Cache global para nomes de usuários
_user_cache = {}


def to_username(user_id, client=None):
    """Converte user ID em nome legível, com cache para performance."""
    if not user_id or user_id == "-" or not client:
        return str(user_id)

    # Verifica cache primeiro
    if user_id in _user_cache:
        return _user_cache[user_id]

    try:
        response = client.users_info(user=user_id)
        # Some mocks/SDK versions return an object with `.data` attribute
        # while others may return a plain dict. Normalize the structure.
        data = getattr(response, "data", response)
        user_info = data.get("user", {})
        # Prioriza display_name, depois real_name, depois name
        name = (
            user_info.get("profile", {}).get("display_name")
            or user_info.get("profile", {}).get("real_name")
            or user_info.get("name")
            or user_id
        )
        _user_cache[user_id] = name
        return name
    except Exception:
        # Em caso de erro, cacheia o ID original para evitar chamadas repetidas
        _user_cache[user_id] = user_id
        return user_id


def to_size(size_bytes, unit="m"):
    """Converte bytes para a unidade especificada (b, k, m, g, t)."""
    try:
        if size_bytes is None or size_bytes == "-" or size_bytes == "":
            return "-"

        size_bytes = int(size_bytes)
        if size_bytes == 0:
            return "0"

        unit = unit.lower()
        units = {"b": (1, "B"), "k": (1024, "KB"), "m": (1024**2, "MB"), "g": (1024**3, "GB"), "t": (1024**4, "TB")}

        if unit not in units:
            unit = "m"  # Default to MB

        divisor, suffix = units[unit]
        converted = size_bytes / divisor

        # Formatação inteligente
        if converted >= 100:
            return f"{converted:.0f} {suffix}"
        elif converted >= 10:
            return f"{converted:.1f} {suffix}"
        else:
            return f"{converted:.2f} {suffix}"
    except Exception:
        return str(size_bytes)


def resolve_channel_id(client, channel_input):
    """Convert channel name or user mention to ID if needed."""
    if not channel_input:
        return "C07R35GU00J"  # Default channel ID

    # If it's already an ID (starts with C, G, D, or U)
    if re.match(r"^[CGDU][A-Z0-9]{8,}$", channel_input):
        return channel_input

    # Remove # or @ if present
    clean_input = channel_input.lstrip("#@").lower()
    found_channels = []

    try:
        # Try public channels with pagination
        cursor = None
        while True:
            response = client.conversations_list(types="public_channel", cursor=cursor, limit=200)

            for channel in response["channels"]:
                if not channel["is_archived"]:
                    if channel["name"].lower() == clean_input:
                        return channel["id"]
                    found_channels.append(f"#{channel['name']} (ID: {channel['id']})")

            cursor = response.get("response_metadata", {}).get("next_cursor")
            if not cursor:
                break

        # Try private channels with pagination
        cursor = None
        while True:
            response = client.conversations_list(types="private_channel", cursor=cursor, limit=200)

            for channel in response["channels"]:
                if not channel["is_archived"]:
                    if channel["name"].lower() == clean_input:
                        return channel["id"]
                    found_channels.append(f"#{channel['name']} (ID: {channel['id']})")

            cursor = response.get("response_metadata", {}).get("next_cursor")
            if not cursor:
                break

        # Try to find user by name or display name
        cursor = None
        while True:
            response = client.users_list(cursor=cursor, limit=200)

            for user in response["members"]:
                if not user.get("deleted") and not user.get("is_bot"):
                    user_name = user.get("name", "").lower()
                    display_name = user.get("profile", {}).get("display_name", "").lower()
                    real_name = user.get("profile", {}).get("real_name", "").lower()

                    if clean_input in [user_name, display_name, real_name]:
                        # Open DM with user
                        dm = client.conversations_open(users=user["id"])
                        if dm["ok"]:
                            return dm["channel"]["id"]

            cursor = response.get("response_metadata", {}).get("next_cursor")
            if not cursor:
                break

        # If we get here, channel/user not found
        print(f"⚠️ Channel/user '{channel_input}' not found. Available channels:", file=sys.stderr)
        for channel in found_channels[:20]:  # Show first 20 channels to avoid too much output
            print(f"  {channel}", file=sys.stderr)
        if len(found_channels) > 20:
            print(f"  ... and {len(found_channels) - 20} more channels", file=sys.stderr)
        print("\nUsing default channel (C07R35GU00J).", file=sys.stderr)
        return "C07R35GU00J"

    except SlackApiError as e:
        print(f"⚠️ Error searching for channels/users: {e.response['error']}. Using default channel.", file=sys.stderr)
        return "C07R35GU00J"


def upload_file(file_path, channel_input=None, output="table", readable=False, show_users=False, size=None):
    """
    Upload a file to Slack with support for channel names or IDs.
    Args:
        file_path (str): Path to the file to upload.
        channel_input (str): Channel ID, name or user mention (optional).
        output (str): Output format: table, json, pretty.
        readable (bool): Show dates in readable format.
        show_users (bool): Show user names instead of IDs.
        size (str): Size unit for display (b, k, m, g, t).
    Returns:
        dict|None: File info dict if successful, None otherwise.
    """
    token = os.environ.get("SLACK_BOT_TOKEN")
    if not token:
        print("❌ Error: Environment variable SLACK_BOT_TOKEN not set")
        print("Set the token before running:")
        print("  export SLACK_BOT_TOKEN=xoxb-your-token")
        return None

    client = WebClient(token=token)
    channel_id = resolve_channel_id(client, channel_input)
    filename = os.path.basename(file_path)
    try:
        response = client.files_upload_v2(
            channel=channel_id,
            file=file_path,
            title=filename,
            initial_comment=f"File sent to {channel_input or 'default channel'}:",
            filename=filename,
        )
        file_info = response.data.get("file") or response.data.get("files", [{}])[0]
        # Output
        # Aplica datas legíveis se solicitado
        if readable:
            if "created" in file_info:
                file_info["created"] = to_readable(file_info["created"])

        # Aplica nomes de usuários se solicitado
        if show_users and "user" in file_info:
            file_info["user"] = to_username(file_info["user"], client)

        # Aplica conversão de tamanho se solicitado
        if size is not None and "size" in file_info:
            file_info["size"] = to_size(file_info["size"], size)
        if output == "json":
            print(json.dumps(file_info, indent=2))
        elif output == "pretty":
            console = Console()
            table = Table(show_header=True, header_style="bold magenta")
            table.add_column("ID", style="dim", width=16)
            table.add_column("Name")
            table.add_column("Type")
            table.add_column("User")
            table.add_column("Size", justify="right")
            table.add_column("Created", justify="right")
            table.add_row(
                file_info.get("id", "-"),
                file_info.get("name", "-"),
                file_info.get("filetype", "-"),
                str(file_info.get("user", "-")),
                str(file_info.get("size", 0)),
                str(file_info.get("created", "-")),
            )
            console.print(table)
        else:
            headers = ["id", "name", "filetype", "user", "size", "created"]
            row = [[file_info.get(h, "-") for h in headers]]
            print(tabulate(row, headers=headers, tablefmt="github"))
        return file_info
    except SlackApiError as e:
        error_message = e.response.get("error", str(e))
        print(f"❌ Error sending file: {error_message}")
        if error_message == "ratelimited":
            retry_after = int(e.response.headers.get("retry-after", 1))
            print(f"⚠️  Rate limit reached. Try again in {retry_after} seconds.")
        return None


def print_usage():
    print(
        """
Usage:
    python slack-cli.py <command> [options]

Commands:
    upload <file_path> [channel_or_user]
    list-remote [filters]
    download <file_id> [--save-as PATH]
    delete-file <file_id>
    delete-files-all [filters]
    file-info <file_id>
    file-share <file_id> <channels>

Examples:
    # Upload to default channel (#mytrash)
    python slack-cli.py upload my_file.md

    # Upload to a channel by name
    python slack-cli.py upload image.jpg #mytrash

    # Upload to a user
    python slack-cli.py upload report.pdf @anderson.ayres
    python slack-cli.py upload report.pdf "Anderson Ayres Bittencourt"

    # Use a channel ID
    python slack-cli.py upload document.pdf C01234567
"""
    )


def list_remote_files(args):
    """
    List files from Slack using files.list API with full argument support and output format options.
    """
    token = os.environ.get("SLACK_BOT_TOKEN")
    if not token:
        print("Error: Environment variable SLACK_BOT_TOKEN not set")
        print("Set the token before running:")
        print("  export SLACK_BOT_TOKEN=xoxb-your-token")
        return 1
    client = WebClient(token=token)
    params = {}
    # Map CLI args to API params
    if args.channel:
        params["channel"] = args.channel
    if args.user:
        params["user"] = args.user
    if args.ts_from:
        params["ts_from"] = args.ts_from
    if args.ts_to:
        params["ts_to"] = args.ts_to
    if args.types and args.types != "all":
        params["types"] = args.types
    elif not args.types or args.types == "all":
        # Define todos os tipos comuns quando não especificado ou 'all'
        params["types"] = (
            "all,auto,text,ai,applescript,binary,boxnote,c,csharp,cpp,css,csv,clojure,coffeescript,cfm,d,dart,diff,dockerfile,erlang,fsharp,fortran,go,groovy,html,handlebars,haskell,haxe,java,javascript,json,kotlin,latex,lisp,lua,markdown,matlab,mumps,objc,ocaml,pascal,perl,php,pig,post,powershell,puppet,python,r,ruby,rust,sql,sass,scala,scheme,shell,smalltalk,swift,tsv,vb,vbscript,velocity,verilog,xml,yaml,zip,pdf,doc,docx,xls,xlsx,ppt,pptx,pages,ai,psd,sketch,figma,framer,invision,gif,jpeg,jpg,png,svg,bmp,webp,ico,tiff,eps,mp3,mp4,m4a,flac,wav,wma,aiff,aac,ogg,3gp,amr,flv,mkv,mov,mpg,wmv,avi,m4v,webm"
        )
    if args.count:
        params["count"] = args.count
    else:
        # Define count padrão para garantir que arquivos sejam retornados
        params["count"] = 100
    if args.page:
        params["page"] = args.page
    if args.team_id:
        params["team_id"] = args.team_id
    if args.show_files_hidden_by_limit:
        params["show_files_hidden_by_limit"] = args.show_files_hidden_by_limit
    if args.cursor:
        params["cursor"] = args.cursor
    try:
        response = client.files_list(**params)
        files = response["files"]

        # Aplica filtros locais (name e id)
        if getattr(args, "name", None):
            files = [f for f in files if args.name.lower() in (f.get("name") or "").lower()]
        if getattr(args, "id", None):
            files = [f for f in files if f.get("id") == args.id]

        # Aplica datas legíveis se solicitado
        if getattr(args, "readable", False):
            for f in files:
                if "created" in f:
                    f["created"] = to_readable(f["created"])

        # Aplica nomes de usuários se solicitado
        if getattr(args, "show_users", False):
            for f in files:
                if "user" in f:
                    f["user"] = to_username(f["user"], client)

        # Aplica conversão de tamanho se solicitado
        size_unit = getattr(args, "size", None)
        if size_unit is not None:
            for f in files:
                if "size" in f:
                    f["size"] = to_size(f["size"], size_unit)
        if args.output == "json":
            print(json.dumps(files, indent=2))
        elif args.output == "pretty":
            console = Console()
            table = Table(show_header=True, header_style="bold magenta")
            table.add_column("ID", style="dim", width=16)
            table.add_column("Name")
            table.add_column("Type")
            table.add_column("User")
            table.add_column("Size", justify="right")
            table.add_column("Created", justify="right")
            for f in files:
                table.add_row(
                    f.get("id", "-"),
                    f.get("name", "-"),
                    f.get("filetype", "-"),
                    str(f.get("user", "-")),
                    str(f.get("size", 0)),
                    str(f.get("created", "-")),
                )
            console.print(table)
        else:  # table
            headers = ["id", "name", "filetype", "user", "size", "created"]
            rows = [[f.get(h, "-") for h in headers] for f in files]
            print(tabulate(rows, headers=headers, tablefmt="github"))
        return 0
    except SlackApiError as e:
        print(f"Error listing files: {e.response.get('error', str(e))}")
        return 2


def delete_file(file_id, output="table", readable=False):
    """
    Delete a file from Slack by file ID.
    Args:
        file_id (str): The ID of the file to delete.
        output (str): Output format: table, json, pretty.
        readable (bool): Show dates in readable format.
    Returns:
        dict: Result dict with status and file_id.
    """
    token = os.environ.get("SLACK_BOT_TOKEN")
    if not token:
        print("❌ Error: Environment variable SLACK_BOT_TOKEN not set")
        print("Set the token before running:")
        print("  export SLACK_BOT_TOKEN=xoxb-your-token")
        return {"ok": False, "error": "no_token", "file_id": file_id}
    client = WebClient(token=token)
    try:
        response = client.files_delete(file=file_id)
        result = {"ok": response["ok"], "file_id": file_id}
        # Aplica datas legíveis se solicitado (placeholder, pois files_delete não retorna datas)
        if readable and "deleted" in result:
            result["deleted"] = to_readable(result["deleted"])
        # Output
        if output == "json":
            print(json.dumps(result, indent=2))
        elif output == "pretty":
            console = Console()
            table = Table(show_header=True, header_style="bold magenta")
            table.add_column("Status")
            table.add_column("File ID")
            table.add_row("Deleted" if result["ok"] else "Failed", result["file_id"])
            console.print(table)
        else:
            headers = ["status", "file_id"]
            row = [["Deleted" if result["ok"] else "Failed", result["file_id"]]]
            print(tabulate(row, headers=headers, tablefmt="github"))
        return result
    except SlackApiError as e:
        error_message = e.response.get("error", str(e))
        print(f"❌ Error deleting file: {error_message}")
        result = {"ok": False, "error": error_message, "file_id": file_id}
        if output == "json":
            print(json.dumps(result, indent=2))
        elif output == "pretty":
            console = Console()
            table = Table(show_header=True, header_style="bold magenta")
            table.add_column("Status")
            table.add_column("File ID")
            table.add_column("Error")
            table.add_row("Failed", file_id, error_message)
            console.print(table)
        else:
            headers = ["status", "file_id", "error"]
            row = [["Failed", file_id, error_message]]
            print(tabulate(row, headers=headers, tablefmt="github"))
        return result


def delete_all_files(types=None, user=None, name=None, output="table", confirm=True, readable=False):
    """
    Delete ALL files uploaded to Slack, with optional filtering by type/user/name.
    Args:
        types (str): File types to filter (comma-separated, e.g. images,pdfs,all).
        user (str): User ID to filter.
        name (str): Substring to match in file name (case-insensitive).
        output (str): Output format: table, json, pretty.
        confirm (bool): Ask for confirmation before deleting.
        readable (bool): Show dates in readable format.
    Returns:
        dict: Summary of deletion results.
    """
    from rich.progress import Progress

    token = os.environ.get("SLACK_BOT_TOKEN")
    if not token:
        print("❌ Error: Environment variable SLACK_BOT_TOKEN not set")
        print("Set the token before running:")
        print("  export SLACK_BOT_TOKEN=xoxb-your-token")
        return {"ok": False, "error": "no_token"}
    client = WebClient(token=token)
    # Paginar para pegar todos os arquivos
    files = []
    page = 1
    while True:
        try:
            resp = client.files_list(types=types, user=user, count=1000, page=page)
            files.extend(resp["files"])
            if not resp.get("paging") or page >= resp["paging"].get("pages", 1):
                break
            page += 1
        except SlackApiError as e:
            print(f"❌ Error listing files: {e.response.get('error', str(e))}")
            break
    # Filtrar por nome se necessário
    if name:
        files = [f for f in files if name.lower() in (f.get("name") or "").lower()]
    if not files:
        print("Nenhum arquivo encontrado para deletar.")
        return {"ok": True, "deleted": 0, "failed": 0, "errors": []}
    if confirm:
        print(f"⚠️  Atenção: Isso irá deletar {len(files)} arquivos do Slack!")
        resp = input("Digite 'SIM' para confirmar: ")
        if resp.strip().upper() != "SIM":
            print("Operação cancelada pelo usuário.")
            return {"ok": False, "deleted": 0, "failed": 0, "errors": ["cancelled"]}
    deleted, failed, errors = 0, 0, []
    results = []
    with Progress() as progress:
        task = progress.add_task("Deletando arquivos...", total=len(files))
        for f in files:
            file_id = f.get("id")
            try:
                del_resp = client.files_delete(file=file_id)
                ok = del_resp["ok"]
                if ok:
                    deleted += 1
                else:
                    failed += 1
                    errors.append({"file_id": file_id, "error": del_resp})
                results.append({"file_id": file_id, "ok": ok})
            except SlackApiError as e:
                failed += 1
                errors.append({"file_id": file_id, "error": e.response.get("error", str(e))})
                results.append(
                    {
                        "file_id": file_id,
                        "ok": False,
                        "error": e.response.get("error", str(e)),
                    }
                )
            progress.update(task, advance=1)
    # Aplica datas legíveis se solicitado
    if readable:
        for f in files:
            if "created" in f:
                f["created"] = to_readable(f["created"])
    # Output resumo
    summary = {
        "ok": failed == 0,
        "deleted": deleted,
        "failed": failed,
        "errors": errors,
        "total": len(files),
    }
    if output == "json":
        print(json.dumps(results, indent=2))
    elif output == "pretty":
        console = Console()
        table = Table(show_header=True, header_style="bold magenta")
        table.add_column("Status")
        table.add_column("File ID")
        for r in results:
            table.add_row("Deleted" if r.get("ok") else "Failed", r["file_id"])
        console.print(table)
    else:
        headers = ["status", "file_id"]
        rows = [["Deleted" if r.get("ok") else "Failed", r["file_id"]] for r in results]
        print(tabulate(rows, headers=headers, tablefmt="github"))
    return summary


def file_info(file_id, output="table", readable=False):
    """
    Get detailed info about a Slack file by its ID.
    Args:
        file_id (str): The ID of the file.
        output (str): Output format: table, json, pretty.
        readable (bool): Show dates in readable format.
    Returns:
        dict|None: File info dict if successful, None otherwise.
    """
    token = os.environ.get("SLACK_BOT_TOKEN")
    if not token:
        print("❌ Error: Environment variable SLACK_BOT_TOKEN not set")
        print("Set the token before running:")
        print("  export SLACK_BOT_TOKEN=xoxb-your-token")
        return None
    client = WebClient(token=token)
    try:
        response = client.files_info(file=file_id)
        file_info = response.get("file", {})
        if readable:
            file_info["created"] = to_readable(file_info.get("created"))
            file_info["timestamp"] = to_readable(file_info.get("timestamp"))
        if output == "json":
            print(json.dumps(file_info, indent=2))
        elif output == "pretty":
            from rich.pretty import pretty_repr

            console = Console()
            table = Table(show_header=True, header_style="bold magenta")
            # Mostra as principais infos em colunas
            table.add_column("Field")
            table.add_column("Value")
            for k in [
                "id",
                "name",
                "filetype",
                "user",
                "size",
                "created",
                "url_private",
                "permalink",
                "title",
                "mimetype",
                "mode",
                "timestamp",
            ]:
                v = file_info.get(k)
                if v is not None:
                    table.add_row(k, str(v))
            # Mostra campos extras
            extras = {
                k: v
                for k, v in file_info.items()
                if k
                not in [
                    "id",
                    "name",
                    "filetype",
                    "user",
                    "size",
                    "created",
                    "url_private",
                    "permalink",
                    "title",
                    "mimetype",
                    "mode",
                    "timestamp",
                ]
            }
            if extras:
                table.add_row("...", pretty_repr(extras))
            console.print(table)
        else:
            # Table simples
            headers = [
                "id",
                "name",
                "filetype",
                "user",
                "size",
                "created",
                "url_private",
                "permalink",
            ]
            row = [[file_info.get(h, "-") for h in headers]]
            print(tabulate(row, headers=headers, tablefmt="github"))
        return file_info
    except SlackApiError as e:
        error_message = e.response.get("error", str(e))
        print(f"❌ Error getting file info: {error_message}")
        return None


def file_share(file_id, channels, output="table", readable=False):
    """
    Share a remote file to one or more Slack channels.
    """
    token = os.environ.get("SLACK_BOT_TOKEN")
    if not token:
        print("❌ Error: Environment variable SLACK_BOT_TOKEN not set")
        print("Set the token before running:")
        print("  export SLACK_BOT_TOKEN=xoxb-your-token")
        return None
    client = WebClient(token=token)
    try:
        channel_list = [c.strip() for c in channels.split(",") if c.strip()]
        # Tornar o arquivo público e pegar o link
        resp_public = client.files_sharedPublicURL(file=file_id)
        file_url = resp_public["file"]["permalink_public"]
        results = []
        for channel in channel_list:
            msg = client.chat_postMessage(channel=channel, text=f"Arquivo compartilhado: {file_url}")
            result = {"channel": channel, "ok": msg["ok"]}
            # Adiciona datas legíveis se houver campos de data
            if readable and "ts" in msg:
                result["ts"] = to_readable(msg["ts"])
            results.append(result)
        # Output igual aos outros comandos
        if output == "json":
            print(json.dumps(results, indent=2))
        elif output == "pretty":
            console = Console()
            table = Table(show_header=True, header_style="bold magenta")
            table.add_column("Channel")
            table.add_column("Status")
            if any("ts" in r for r in results):
                table.add_column("Timestamp")
            for r in results:
                row = [r["channel"], "OK" if r["ok"] else "Failed"]
                if "ts" in r:
                    row.append(r["ts"])
                table.add_row(*row)
            console.print(table)
        else:
            headers = ["channel", "status"]
            if any("ts" in r for r in results):
                headers.append("timestamp")
            rows = []
            for r in results:
                row = [r["channel"], "OK" if r["ok"] else "Failed"]
                if "ts" in r:
                    row.append(r["ts"])
                rows.append(row)
            print(tabulate(rows, headers=headers, tablefmt="github"))
        return results
    except SlackApiError as e:
        error_message = e.response.get("error", str(e))
        print(f"❌ Error sharing file: {error_message}")
        return None


def download_file(file_id, save_as=None, output="table", readable=False, show_users=False, size=None):
    """
    Download a file from Slack by ID.
    Args:
        file_id: Slack file ID to download
        save_as: Optional custom filename/path to save the file
        output: Output format (table, json, pretty)
        readable: Convert timestamps to readable format
        show_users: Convert user IDs to usernames
        size: Convert file sizes to specified unit
    """
    token = os.environ.get("SLACK_BOT_TOKEN")
    if not token:
        print("❌ Error: Environment variable SLACK_BOT_TOKEN not set", file=sys.stderr)
        print("Set the token before running:", file=sys.stderr)
        print("  export SLACK_BOT_TOKEN=xoxb-your-token", file=sys.stderr)
        return None

    client = WebClient(token=token)

    try:
        # Get file info to get download URL and filename
        response = client.files_info(file=file_id)
        file_info = response.get("file", {})

        if not file_info:
            print(f"❌ Error: File {file_id} not found", file=sys.stderr)
            return None

        # Get download URL and original filename
        download_url = file_info.get("url_private")
        original_filename = file_info.get("name", f"file_{file_id}")

        if not download_url:
            print(f"❌ Error: No download URL available for file {file_id}", file=sys.stderr)
            return None

        # Determine final filename
        if save_as:
            final_filename = save_as
        else:
            final_filename = original_filename

        # Create directory if needed
        final_path = Path(final_filename)
        final_path.parent.mkdir(parents=True, exist_ok=True)

        # Download the file with progress bar
        headers = {"Authorization": f"Bearer {token}"}

        with requests.get(download_url, headers=headers, stream=True) as r:
            r.raise_for_status()
            total_size = int(r.headers.get("content-length", 0))

            with Progress(
                TextColumn("[progress.description]{task.description}"),
                BarColumn(),
                TextColumn("[progress.percentage]{task.percentage:>3.0f}%"),
                TextColumn("•"),
                TextColumn("{task.completed}/{task.total} bytes"),
                TimeRemainingColumn(),
                console=Console(file=sys.stderr),
            ) as progress:
                task = progress.add_task(f"Downloading {original_filename}", total=total_size)

                with open(final_path, "wb") as f:
                    for chunk in r.iter_content(chunk_size=8192):
                        if chunk:
                            f.write(chunk)
                            progress.update(task, advance=len(chunk))

        # Prepare result info
        result = {
            "file_id": file_id,
            "original_name": original_filename,
            "saved_as": str(final_path),
            "size": file_info.get("size", 0),
            "filetype": file_info.get("filetype", "unknown"),
            "created": file_info.get("created"),
            "user": file_info.get("user"),
            "download_success": True,
        }

        # Apply formatting options
        if readable and "created" in result:
            result["created"] = to_readable(result["created"])

        if show_users and "user" in result:
            result["user"] = to_username(result["user"], client)

        if size is not None and "size" in result:
            result["size"] = to_size(result["size"], size)

        # Output result
        if output == "json":
            print(json.dumps(result, indent=2))
        elif output == "pretty":
            console = Console()
            table = Table(show_header=True, header_style="bold magenta")
            table.add_column("Property")
            table.add_column("Value")

            for key, value in result.items():
                if key != "download_success":
                    table.add_row(key.replace("_", " ").title(), str(value))

            console.print(table)
            console.print(f"✅ [green]File downloaded successfully to: {final_path}[/green]")
        else:
            # Table format
            headers = ["file_id", "original_name", "saved_as", "size", "filetype"]
            row = [result.get(h, "-") for h in headers]
            print(tabulate([row], headers=headers, tablefmt="github"))
            print(f"✅ File downloaded successfully to: {final_path}")

        return result

    except requests.exceptions.RequestException as e:
        print(f"❌ Error downloading file: {e}", file=sys.stderr)
        return None
    except SlackApiError as e:
        error_message = e.response.get("error", str(e))
        print(f"❌ Error getting file info: {error_message}", file=sys.stderr)
        return None
    except Exception as e:
        print(f"❌ Unexpected error: {e}", file=sys.stderr)
        return None


def main():
    parser = argparse.ArgumentParser(description="Slack file upload, listing and deletion tool.")
    subparsers = parser.add_subparsers(dest="command")

    # List remote files parser
    list_parser = subparsers.add_parser("list-remote", help="List remote files from Slack.")
    list_parser.add_argument("--channel", help="Filter by channel ID.")
    list_parser.add_argument("--user", help="Filter by user ID.")
    list_parser.add_argument("--ts-from", dest="ts_from", help="Filter by timestamp from.")
    list_parser.add_argument("--ts-to", dest="ts_to", help="Filter by timestamp to.")
    list_parser.add_argument(
        "--types",
        help="File types (comma-separated, e.g. all,spaces,snippets,images,gdocs,zips,pdfs,canvas,etc...)",
    )
    list_parser.add_argument("--count", type=int, help="Number of items to return per page.")
    list_parser.add_argument("--page", type=int, help="Page number of results to return.")
    list_parser.add_argument("--team-id", dest="team_id", help="Team ID to filter.")
    list_parser.add_argument(
        "--show-files-hidden-by-limit",
        action="store_true",
        help="Show files hidden by limit.",
    )
    list_parser.add_argument("--cursor", help="Paginate through collections of data.")
    list_parser.add_argument("--name", help="Filter by file name (substring, case-insensitive).")
    list_parser.add_argument("--id", help="Filter by specific file ID.")
    list_parser.add_argument(
        "--output",
        choices=["table", "json", "pretty"],
        default="table",
        help="Output format.",
    )
    list_parser.add_argument("--readable", action="store_true", help="Show dates in readable format.")
    list_parser.add_argument("--show-users", action="store_true", help="Show user names instead of IDs.")
    list_parser.add_argument(
        "--size",
        choices=["b", "k", "m", "g", "t"],
        nargs="?",
        const="m",
        default=None,
        help="Size unit: b(ytes), k(B), m(B), g(B), t(B). Default when used: m(B).",
    )

    # Upload parser
    upload_parser = subparsers.add_parser("upload", help="Upload a file to Slack.")
    upload_parser.add_argument("file_path", help="Path to the file to be sent.")
    upload_parser.add_argument("channel_id_or_name", nargs="?", help="Channel ID, name or user.")
    upload_parser.add_argument(
        "--output",
        choices=["table", "json", "pretty"],
        default="table",
        help="Output format.",
    )
    upload_parser.add_argument("--readable", action="store_true", help="Show dates in readable format.")
    upload_parser.add_argument("--show-users", action="store_true", help="Show user names instead of IDs.")
    upload_parser.add_argument(
        "--size",
        choices=["b", "k", "m", "g", "t"],
        nargs="?",
        const="m",
        default=None,
        help="Size unit: b(ytes), k(B), m(B), g(B), t(B). Default when used: m(B).",
    )

    # Delete file parser
    delete_parser = subparsers.add_parser("delete-file", help="Delete a remote file from Slack by file ID.")
    delete_parser.add_argument("file_id", help="ID of the file to delete.")
    delete_parser.add_argument(
        "--output",
        choices=["table", "json", "pretty"],
        default="table",
        help="Output format.",
    )
    delete_parser.add_argument("--readable", action="store_true", help="Show dates in readable format.")
    delete_parser.add_argument("--show-users", action="store_true", help="Show user names instead of IDs.")
    delete_parser.add_argument(
        "--size",
        choices=["b", "k", "m", "g", "t"],
        nargs="?",
        const="m",
        default=None,
        help="Size unit: b(ytes), k(B), m(B), g(B), t(B). Default when used: m(B).",
    )

    # Delete all files parser
    delete_all_parser = subparsers.add_parser(
        "delete-files-all", help="Delete ALL remote files from Slack (dangerous!)"
    )
    delete_all_parser.add_argument(
        "--types",
        help="File types (comma-separated, e.g. all,spaces,snippets,images,gdocs,zips,pdfs,canvas,etc...)",
    )
    delete_all_parser.add_argument("--user", help="Filter by user ID.")
    delete_all_parser.add_argument("--name", help="Filter by file name (substring, case-insensitive)")
    delete_all_parser.add_argument(
        "--output",
        choices=["table", "json", "pretty"],
        default="table",
        help="Output format.",
    )
    delete_all_parser.add_argument("--yes", action="store_true", help="Skip confirmation prompt.")
    delete_all_parser.add_argument("--readable", action="store_true", help="Show dates in readable format.")
    delete_all_parser.add_argument("--show-users", action="store_true", help="Show user names instead of IDs.")
    delete_all_parser.add_argument(
        "--size",
        choices=["b", "k", "m", "g", "t"],
        nargs="?",
        const="m",
        default=None,
        help="Size unit: b(ytes), k(B), m(B), g(B), t(B). Default when used: m(B).",
    )

    # File info parser
    info_parser = subparsers.add_parser("file-info", help="Show detailed info about a Slack file by ID.")
    info_parser.add_argument("file_id", help="ID of the file to inspect.")
    info_parser.add_argument(
        "--output",
        choices=["table", "json", "pretty"],
        default="table",
        help="Output format.",
    )
    info_parser.add_argument("--readable", action="store_true", help="Show dates in readable format.")
    info_parser.add_argument("--show-users", action="store_true", help="Show user names instead of IDs.")
    info_parser.add_argument(
        "--size",
        choices=["b", "k", "m", "g", "t"],
        nargs="?",
        const="m",
        default=None,
        help="Size unit: b(ytes), k(B), m(B), g(B), t(B). Default when used: m(B).",
    )

    # File share parser
    share_parser = subparsers.add_parser("file-share", help="Share a remote file to one or more Slack channels.")
    share_parser.add_argument("file_id", help="ID of the file to share.")
    share_parser.add_argument("channels", help="Comma-separated list of channel IDs.")
    share_parser.add_argument(
        "--output",
        choices=["table", "json", "pretty"],
        default="table",
        help="Output format.",
    )
    share_parser.add_argument("--readable", action="store_true", help="Show dates in readable format.")
    share_parser.add_argument("--show-users", action="store_true", help="Show user names instead of IDs.")
    share_parser.add_argument(
        "--size",
        choices=["b", "k", "m", "g", "t"],
        nargs="?",
        const="m",
        default=None,
        help="Size unit: b(ytes), k(B), m(B), g(B), t(B). Default when used: m(B).",
    )

    # Download file parser
    download_parser = subparsers.add_parser("download", help="Download a file from Slack by ID.")
    download_parser.add_argument("file_id", help="Slack file ID to download.")
    download_parser.add_argument("--save-as", help="Custom filename/path to save the file (optional).")
    download_parser.add_argument(
        "--output",
        choices=["table", "json", "pretty"],
        default="table",
        help="Output format.",
    )
    download_parser.add_argument("--readable", action="store_true", help="Show dates in readable format.")
    download_parser.add_argument("--show-users", action="store_true", help="Show user names instead of IDs.")
    download_parser.add_argument(
        "--size",
        choices=["b", "k", "m", "g", "t"],
        nargs="?",
        const="m",
        default=None,
        help="Size unit: b(ytes), k(B), m(B), g(B), t(B). Default when used: m(B).",
    )

    args = parser.parse_args()

    if args.command == "upload":
        if not os.path.isfile(args.file_path):
            print(f"❌ Error: File not found: {args.file_path}")
            sys.exit(1)
        upload_file(
            args.file_path,
            args.channel_id_or_name,
            args.output,
            readable=getattr(args, "readable", False),
            show_users=getattr(args, "show_users", False),
            size=getattr(args, "size", None),
        )
    elif args.command == "list-remote":
        sys.exit(list_remote_files(args))
    elif args.command == "delete-file":
        delete_file(args.file_id, args.output, readable=getattr(args, "readable", False))
    elif args.command == "delete-files-all":
        delete_all_files(
            args.types,
            args.user,
            args.name,
            args.output,
            not args.yes,
            readable=getattr(args, "readable", False),
        )
    elif args.command == "file-info":
        file_info(args.file_id, output=args.output, readable=args.readable)
    elif args.command == "file-share":
        file_share(
            args.file_id,
            args.channels,
            args.output,
            readable=getattr(args, "readable", False),
        )
    elif args.command == "download":
        download_file(
            args.file_id,
            save_as=getattr(args, "save_as", None),
            output=args.output,
            readable=getattr(args, "readable", False),
            show_users=getattr(args, "show_users", False),
            size=getattr(args, "size", None),
        )
    else:
        print_usage()
        sys.exit(1)


if __name__ == "__main__":
    main()
