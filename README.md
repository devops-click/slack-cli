# Slack CLI Tool

A powerful command-line interface for managing Slack files with advanced filtering, formatting, and automation capabilities.

## Features

- 📁 **File Management**: Upload, download, list, and delete files
- 🔍 **Advanced Filtering**: Filter by name, ID, type, user, channel, and date range
- 📊 **Multiple Output Formats**: Table, JSON, and pretty-formatted output
- 🕒 **Human-Readable Dates**: Convert Unix timestamps to readable format
- 👤 **User Name Resolution**: Convert user IDs to readable names
- 📏 **Flexible Size Units**: Display file sizes in bytes, KB, MB, GB, or TB
- 🚀 **Automation-Friendly**: JSON output for scripting and automation
- 📈 **Progress Tracking**: Visual progress bars for downloads and bulk operations
- 🔗 **Link Sharing**: Share files to channels

## Installation

### References

- [https://tools.slack.dev/python-slack-sdk/tutorial/uploading-files/](https://tools.slack.dev/python-slack-sdk/tutorial/uploading-files/)
- [https://github.com/slackapi/python-slack-sdk](https://github.com/slackapi/python-slack-sdk)
- [https://api.slack.com/messaging/files#upload](https://api.slack.com/messaging/files#upload)
- [https://api.slack.com/methods/files.list](https://api.slack.com/methods/files.list)

### Prerequisites

- Python 3.7+
- Slack Bot Token with appropriate permissions

### Setup

1. **Clone or download the script**:

   ```bash
   wget -O slack-cli.py https://raw.githubusercontent.com/devops-click/slack-cli/main/slack-cli.py
   chmod +x slack-cli.py
   ```

2. **Create and activate a virtual environment, then install dependencies**:

   ```bash
   python3 -m venv venv
   source venv/bin/activate
   pip install -r requirements.txt
   ```

3. **Set up your Slack Bot Token**:

   ```bash
   export SLACK_BOT_TOKEN=xoxb-your-bot-token-here
   ```

#### Optional: direnv auto-activation

If you use direnv, you can auto-activate the virtualenv when entering this directory. Create a `.envrc` file like this (already provided in this repo if you pulled all files):

```bash
if [ -d "venv" ]; then
  source "venv/bin/activate"
else
  python3 -m venv venv
  source "venv/bin/activate"
fi
```

Then run:

```bash
direnv allow
```

Note: Always ensure the venv is active before running commands in this project:

```bash
source venv/bin/activate
```

### Slack App Permissions

Your Slack app needs these OAuth scopes:

- `files:read` - Read file information
- `files:write` - Upload and delete files
- `users:read` - Resolve user names (for --show-users)
- `channels:read` - Access channel information
- `chat:write` - Share links to channels

## Commands Overview

| Command | Description |
|---------|-------------|
| `upload` | Upload a file to Slack |
| `list-remote` | List files from Slack with filtering |
| `download` | Download a file by ID |
| `delete-file` | Delete a specific file |
| `delete-files-all` | Delete multiple files with filters |
| `file-info` | Get detailed information about a file |
| `file-share` | Share a file to channels |
| `share-link` | Not supported in this version |

## Global Arguments

All commands support these global formatting options:

| Argument | Description | Example |
|----------|-------------|---------|
| `--output` | Output format: `table`, `json`, `pretty` | `--output json` |
| `--readable` | Convert timestamps to human-readable dates | `--readable` |
| `--show-users` | Convert user IDs to user names | `--show-users` |
| `--size` | Convert file sizes to specified unit: `b`, `k`, `m`, `g`, `t` | `--size m` |

## Detailed Command Reference

### 1. Upload Files

Upload a file to a Slack channel or user.

```bash
# Basic upload to channel
python slack-cli.py upload document.pdf "#general"

# Upload to user (DM)
python slack-cli.py upload report.xlsx "@anderson.ayres"

# Upload with formatted output
python slack-cli.py upload image.jpg "#design" --output pretty --readable --show-users --size m
```

**Arguments:**

- `file_path`: Path to the file to upload
- `channel_or_user`: Channel ID/name or user ID/name (with @ prefix)
- `--output`: Output format (default: table)
- Global formatting arguments supported

### 2. List Remote Files

List and filter files from your Slack workspace.

```bash
# List all files
python slack-cli.py list-remote

# Filter by file type
python slack-cli.py list-remote --types pdfs

# Filter by name (substring match)
python slack-cli.py list-remote --name report

# Filter by specific file ID
python slack-cli.py list-remote --id F099A43KKQE

# Complex filtering with formatting
python slack-cli.py list-remote --types "pdfs,images" --name project --user U050ZUYYYY0 --readable --show-users --size m --output pretty
```

**Arguments:**

- `--types`: File types (pdfs, images, etc.) or "all" for all types
- `--name`: Filter by filename (case-insensitive substring)
- `--id`: Filter by specific file ID
- `--user`: Filter by user ID
- `--channel`: Filter by channel ID
- `--ts_from`: Filter files after timestamp
- `--ts_to`: Filter files before timestamp
- `--count`: Maximum number of files to return
- `--page`: Page number for pagination
- Global formatting arguments supported

### 3. Download Files

Download files from Slack to your local machine.

```bash
# Download with original filename
python slack-cli.py download F099A43KKQE

# Download with custom filename
python slack-cli.py download F099A43KKQE --save-as "my-report.pdf"

# Download to specific directory
python slack-cli.py download F099A43KKQE --save-as "downloads/reports/report-2025.pdf"

# Download with detailed information
python slack-cli.py download F099A43KKQE --save-as "report.pdf" --readable --show-users --size m --output pretty
```

**Arguments:**

- `file_id`: Slack file ID to download
- `--save-as`: Custom filename/path (optional)
- `--output`: Output format (default: table)
- Global formatting arguments supported

**Features:**

- Progress bar during download
- Automatic directory creation
- Original filename preservation
- Detailed download information

### 4. Delete Files

Delete specific files or bulk delete with filters.

```bash
# Delete a specific file
python slack-cli.py delete-file F099A43KKQE

# Delete with confirmation and details
python slack-cli.py delete-file F099A43KKQE --output pretty --readable --show-users

# Bulk delete with filters (DANGEROUS - use with caution)
python slack-cli.py delete-files-all --types pdfs --name "old-report" --confirm
```

**Arguments:**

- `file_id`: Slack file ID to delete
- `--confirm`: Required for bulk delete operations
- `--output`: Output format (default: table)
- Global formatting arguments supported

### 5. File Information

Get detailed information about a specific file.

```bash
# Basic file info
python slack-cli.py file-info F099A43KKQE

# Detailed formatted info
python slack-cli.py file-info F099A43KKQE --output pretty --readable --show-users --size m
```

**Arguments:**

- `file_id`: Slack file ID
- `--output`: Output format (default: table)
- Global formatting arguments supported

### 6. Share Files

Share existing Slack files to channels.

```bash
# Share file to single channel
python slack-cli.py file-share F099A43KKQE "#general"

# Share to multiple channels
python slack-cli.py file-share F099A43KKQE "#general,#development,#design"

# Share with formatted output
python slack-cli.py file-share F099A43KKQE "#general" --output pretty --readable
```

**Arguments:**

- `file_id`: Slack file ID to share
- `channels`: Comma-separated list of channel IDs or names
- `--output`: Output format (default: table)
- Global formatting arguments supported

### 7. Share Links (deprecated)

External link sharing is not supported in this version. Use `file-share` to share existing Slack files to channels.

```bash
# Share file to a channel (replacement)
python slack-cli.py file-share F099A43KKQE "#general"
```

## Output Formats

### Table Format (Default)

```text
| id          | name        | filetype | user        | size    | created    |
|-------------|-------------|----------|-------------|---------|------------|
| F099A43KKQE | report.pdf  | pdf      | U050ZUYYYY0 | 1048576 | 1754564520 |
```

### JSON Format (Automation-Friendly)

```json
[
  {
    "id": "F099A43KKQE",
    "name": "report.pdf",
    "filetype": "pdf",
    "user": "U050ZUYYYY0",
    "size": 1048576,
    "created": 1754564520
  }
]
```

### Pretty Format (Human-Readable)

```text
┏━━━━━━━━━━━━━━━━━━┳━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓
┃ ID               ┃ Name                                            ┃
┡━━━━━━━━━━━━━━━━━━╇━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┩
│ F099A43KKQE      │ report.pdf                                      │
└──────────────────┴─────────────────────────────────────────────────┘
```

## Global Formatting Options

### Readable Dates (`--readable`)

Converts Unix timestamps to human-readable format:

- **Without**: `1754564520`
- **With**: `2025-08-07 16:03:15`

### User Names (`--show-users`)

Converts user IDs to readable names:

- **Without**: `U050ZUYYYY0`
- **With**: `Anderson Ayres`

### Size Units (`--size`)

Converts file sizes to specified units:

- **Default** (no --size): Raw bytes (`1048576`)
- **--size** (no unit): Megabytes (`1.00 MB`)
- **--size k**: Kilobytes (`1024 KB`)
- **--size g**: Gigabytes (`0.00 GB`)

## Practical Examples

### Daily Workflow Examples

```bash
# Morning routine: Check recent files
python slack-cli.py list-remote --count 10 --readable --show-users --size --output pretty

# Find and download a specific report
python slack-cli.py list-remote --name "quarterly-report" --types pdfs --output table
python slack-cli.py download F099A43KKQE --save-as "reports/q4-2024.pdf"

# Clean up old test files
python slack-cli.py list-remote --name "test" --types "images,pdfs" --output json | jq -r '.[].id' | head -5
# Review the list, then delete specific files
python slack-cli.py delete-file F099A43KKQE
```

### Automation Scripts

```bash
#!/bin/bash
# Backup important files daily

# Set token
export SLACK_BOT_TOKEN=$(op read "op://path/to/slack-token")

# Create backup directory
mkdir -p "backups/$(date +%Y-%m-%d)"

# Get list of important files
python slack-cli.py list-remote --name "important" --output json > file-list.json

# Download each file
jq -r '.[].id' file-list.json | while read file_id; do
    filename=$(jq -r ".[] | select(.id==\"$file_id\") | .name" file-list.json)
    python slack-cli.py download "$file_id" --save-as "backups/$(date +%Y-%m-%d)/$filename"
done
```

### Bulk Operations

```bash
# Find large files for cleanup
python slack-cli.py list-remote --output json | jq '.[] | select(.size > 10000000) | {id, name, size}'

# Share multiple files to a project channel
for file_id in F099A43KKQE F099B44LLRF F099C55MMSG; do
    python slack-cli.py file-share "$file_id" "#project-alpha"
done

# Generate file inventory report
python slack-cli.py list-remote --readable --show-users --size m --output json > inventory.json
```

## Error Handling

The tool provides clear error messages and uses appropriate exit codes:

- **Authentication errors**: Check your `SLACK_BOT_TOKEN`
- **Permission errors**: Verify your app has required scopes
- **File not found**: Invalid file ID or file was deleted
- **Network errors**: Connection issues with Slack API
- **File system errors**: Permission issues writing to local files

All errors are sent to `stderr` to avoid interfering with JSON output for automation.

## Advanced Usage

### Combining with Other Tools

```bash
# Use with jq for JSON processing
python slack-cli.py list-remote --output json | jq '.[] | select(.filetype=="pdf") | .name'

# Use with grep for text filtering
python slack-cli.py list-remote --output table | grep -i "report"

# Use with xargs for batch operations
python slack-cli.py list-remote --name "temp" --output json | jq -r '.[].id' | xargs -I {} python slack-cli.py delete-file {}
```

### Environment Variables

```bash
# Set token from 1Password
export SLACK_BOT_TOKEN=$(op read "op://vault/item/field")

# Set token from file
export SLACK_BOT_TOKEN=$(cat ~/.slack-token)

# Set token inline (not recommended for production)
SLACK_BOT_TOKEN=xoxb-your-token python slack-cli.py list-remote
```

## Troubleshooting

### Common Issues

1. **"Environment variable SLACK_BOT_TOKEN not set"**

   ```bash
   export SLACK_BOT_TOKEN=xoxb-your-token-here
   ```

2. **"Permission denied" errors**
   - Check your Slack app has the required OAuth scopes
   - Verify the bot is added to channels you're trying to access

3. **"File not found" errors**
   - File ID may be invalid or file was deleted
   - Use `list-remote` to find correct file IDs

4. **Empty results from `list-remote`**
   - Try using `--types all` to see all file types
   - Check if you have permission to see files in the workspace

### Debug Mode

For debugging API calls, you can inspect the raw responses by using JSON output:

```bash
python slack-cli.py file-info F099A43KKQE --output json | jq .
```

## Contributing

This tool is designed to be easily extensible. Key areas for contribution:

- Additional file operations (move, copy, etc.)
- More filtering options
- Integration with other services
- Performance optimizations
- Additional output formats

## License

This project is open source. Please check the repository for license details.

## Support

For issues and feature requests, please use the GitHub repository issue tracker.

---

**Note**: Always test commands with non-critical files first, especially bulk operations like `delete-files-all`. The tool is powerful and can perform irreversible operations.
