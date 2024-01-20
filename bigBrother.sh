#!/opt/homebrew/bin/bash

# the track folder config file
TRACK_FILE_PATH="$(pwd)/.track"
TRACK_ITEMS_PATH="$(pwd)/.track_items"

FIRST_RUN=false
if ! [ -e "$TRACK_FILE_PATH" ]; then
  FIRST_RUN=true

  # first parameter is track path
  TRACK_PATH=$1
  #echo "$TRACK_PATH"

  # the path is not valid or does not exist, fail
  if ! [ -d "$TRACK_PATH" ]; then
    echo >&2 "Must include valid path"
    exit 1
  fi

  # parameters 2-n are the tracked files/folders (empty means all)
  shift
  TRACK_ITEMS="$@"
  #echo "$TRACK_ITEMS"

  echo "$TRACK_PATH" >"$TRACK_FILE_PATH"
  echo "$TRACK_ITEMS" >"$TRACK_ITEMS_PATH"

  echo "Welcome to the Big Brother"
else
  TRACK_PATH=$(cat "$TRACK_FILE_PATH")
#  echo "TRACK_PATH - ${TRACK_PATH}"

  TRACK_ITEMS=$(cat "$TRACK_ITEMS_PATH")
#  echo "TRACK_ITEMS - ${TRACK_ITEMS}"
fi

# prepare two history config files
PREV_FILE_ITEMS_PATH="${TRACK_PATH}/.track_files"
PREV_FOLDER_ITEMS_PATH="${TRACK_PATH}/.track_folders"

touch "${PREV_FILE_ITEMS_PATH}"
touch "${PREV_FOLDER_ITEMS_PATH}"

# change bash default delimiter to new line
SAVE_IFS=$IFS
IFS=$'\n'

# if track items is empty, then set empty array
if [ -z "$TRACK_ITEMS" ]; then
  TRACK_ITEMS=()
else
  TRACK_ITEMS=($TRACK_ITEMS)
fi
#echo "TRACK_ITEMS - ${TRACK_ITEMS[*]}"

# read the files history into array
PREV_FILE_ITEMS=($(cat "$PREV_FILE_ITEMS_PATH"))
#echo "PREV_FILE_ITEMS - ${PREV_FILE_ITEMS[*]}"

# read the folders history into array
PREV_FOLDER_ITEMS=($(cat "$PREV_FOLDER_ITEMS_PATH"))
#echo "PREV_FOLDER_ITEMS - ${PREV_FOLDER_ITEMS[*]}"

# read the current files into array
# ls -p appends / to folders, grep -v filters items without / (meaning files)
CURRENT_FILE_ITEMS=($(ls -p "${TRACK_PATH}" | grep -v /))
#echo "CURRENT_FILE_ITEMS - ${CURRENT_FILE_ITEMS[*]}"

# read the current folders into array
# ls -p appends / to folders, grep filters items with / (meaning folders)
CURRENT_FOLDER_ITEMS=($(ls -p "${TRACK_PATH}" | grep /))
#echo "CURRENT_FOLDER_ITEMS- ${CURRENT_FOLDER_ITEMS[*]}"

# return the default delimiter
IFS=$SAVE_IFS

# first run, save current state
if [ "$FIRST_RUN" = true ]; then
  printf "%s\n" "${CURRENT_FOLDER_ITEMS[@]}" >"$PREV_FOLDER_ITEMS_PATH"
  printf "%s\n" "${CURRENT_FILE_ITEMS[@]}" >"$PREV_FILE_ITEMS_PATH"
  exit 0
fi

# check if folders deleted by running on prev folders, and not finding them in current folders
for prev_item in "${PREV_FOLDER_ITEMS[@]}"; do

  # use printf and grep to check if prev_item is in TRACK_ITEMS
  # if not, we can skip
  if [ ${#TRACK_ITEMS[@]} -ne 0 ] && ! printf '%s/\n' $TRACK_ITEMS | grep -qFx -- "$prev_item"; then
    continue
  fi

  FOUND=false
  for curr_item in "${CURRENT_FOLDER_ITEMS[@]}"; do
    if [ "$prev_item" = "$curr_item" ]; then
      FOUND=true
      break
    fi
  done

  # if we didn't find the folder
  if [ "$FOUND" = false ]; then
    echo >&2 "Folder deleted: ${prev_item::-1}"
  fi
done

# check if folders created by running on curr folders, and not finding them in prev folders
for curr_item in "${CURRENT_FOLDER_ITEMS[@]}"; do

  # use printf and grep to check if prev_item is in TRACK_ITEMS
  # if not, we can skip
  if [ ${#TRACK_ITEMS[@]} -ne 0 ] && ! printf '%s/\n' $TRACK_ITEMS | grep -qFx -- "$curr_item"; then
    continue
  fi

  FOUND=false
  for prev_item in "${PREV_FOLDER_ITEMS[@]}"; do
    if [ "$prev_item" = "$curr_item" ]; then
      FOUND=true
      break
    fi
  done

  # if we found the folder
  if [ "$FOUND" = false ]; then
    echo >&2 "Folder created: ${curr_item::-1}"
  fi
done

# check if files deleted by running on prev files, and not finding them in current files
for prev_item in "${PREV_FILE_ITEMS[@]}"; do

  # use printf and grep to check if prev_item is in TRACK_ITEMS
  # if not, we can skip
  if [ ${#TRACK_ITEMS[@]} -ne 0 ] && ! printf '%s\n' $TRACK_ITEMS | grep -qFx -- "$prev_item"; then
    continue
  fi

  FOUND=false
  for curr_item in "${CURRENT_FILE_ITEMS[@]}"; do
    if [ "$prev_item" = "$curr_item" ]; then
      FOUND=true
      break
    fi
  done

  #
  if [ "$FOUND" = 'false' ]; then
    echo >&2 "File deleted: ${prev_item}"
  fi
done

# check if files created by running on curr files, and not finding them in prev files
for curr_item in "${CURRENT_FILE_ITEMS[@]}"; do

  # use printf and grep to check if prev_item is in TRACK_ITEMS
  # if not, we can skip
  if [ ${#TRACK_ITEMS[@]} -ne 0 ] && ! printf '%s\n' $TRACK_ITEMS | grep -qFx -- "$curr_item"; then
    continue
  fi

  FOUND=false
  for prev_item in "${PREV_FILE_ITEMS[@]}"; do
    if [ "$prev_item" = "$curr_item" ]; then
      FOUND=true
      break
    fi
  done

  #
  if [ "$FOUND" = 'false' ]; then
    echo >&2 "File created: ${curr_item}"
  fi
done

printf "%s\n" "${CURRENT_FOLDER_ITEMS[@]}" >"$PREV_FOLDER_ITEMS_PATH"
printf "%s\n" "${CURRENT_FILE_ITEMS[@]}" >"$PREV_FILE_ITEMS_PATH"
